#!/usr/bin/env python3

import os
import sys
import uuid
import datetime
from textwrap import dedent

import yaml
import argparse

from dotenv import dotenv_values


# Determine the absolute path to the 'iac' directory
iac_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
# Add this directory to sys.path,
# so that we can import the iac/lib module when we run pulumi from withing the iac/scripts directory.
sys.path.insert(0, iac_folder)

from lib.branding_assets import branding_archive_name, fetch_deployment_assets, \
    product_repository, unpacked_assets_dir
from frontend.prepare_frontend import download_frontend_bundle
from admin_frontend.prepare_admin_frontend import download_admin_frontend_bundle

from environment.env_types import EnvironmentTypes
from _iac_types import IaCModules, Environment, StackConfigs
from scripts.formatters import construct_artifacts_version
from lib import get_pulumi_stack_outputs, MAIN_SECRET_VERSION, construct_artifacts_dir, \
    download_generic_artifacts_file, get_file_as_string, Version
from _common import add_select_environments_arguments, write_config_to_pulumi_yaml_file, \
    get_environment_stack_configurations, get_environment_environment_variables, compare_to_template, \
    collect_template_problems, find_placeholder_values, report_problems, find_environments
from _preflight import run_live_checks


base_templates_dir = os.path.join(iac_folder, "templates")
templates_dir = os.path.join(iac_folder, "scripts", "_tmp")
environment_variables_added_by_the_script = ["DEPLOYMENT_RUN_NUMBER", "TARGET_GIT_BRANCH_NAME",
                                             "TARGET_GIT_SHA", "PREPARE_TIME", "ENV_VARS_SECRETS_PATH",
                                             "STACK_CONFIG_SECRET_PATH"]


def _download_templates(*,
                        realm_name: str,
                        deployment_number: str,
                        version: Version) -> None:
    """
    Download the templates necessary for this configuration.
    """
    formatted_artifacts_version = construct_artifacts_version(
        git_branch_name=version.git_branch_name,
        git_sha=version.git_sha
    )

    realm_outputs = get_pulumi_stack_outputs(stack_name=realm_name, module="realm")
    # The product's own artifacts: templates and the two frontend bundles. These come from
    # wherever the realm says the product is published, which is its own repository unless a
    # publisher was configured.
    realm_generic_repository = product_repository(realm_outputs)

    current_templates_dir = construct_artifacts_dir(
        deployment_number=deployment_number,
        fully_qualified_version=formatted_artifacts_version)

    # artifacts dir, the folder to store the templates files.
    artifacts_destination_dir = os.path.join(templates_dir, current_templates_dir)
    os.makedirs(artifacts_destination_dir, exist_ok=False)

    download_generic_artifacts_file(
        repository=realm_generic_repository,
        output_dir=artifacts_destination_dir,
        version=formatted_artifacts_version,
        file_name="env.template",
    )

    download_generic_artifacts_file(
        repository=realm_generic_repository,
        output_dir=artifacts_destination_dir,
        version=formatted_artifacts_version,
        file_name="stack_config.template.yaml",
    )


def _download_branding_assets(*, realm_name: str, stack_name: str, version: Version) -> None:
    """
    Fetch this deployment's own asset files, if it uploaded any.

    A deployment that supplied none is the ordinary case and not an error: it shows the
    product's own marks. Whether it supplied any is asked of the repository rather than
    inferred from a download failing, because every other way the download can fail - no
    permission, no network, a file of the same name already on disk - used to be
    indistinguishable from supplying none, and the deployment went on to serve the previous
    deployment's logos and documents under this one's name.
    """
    formatted_version = construct_artifacts_version(
        git_branch_name=version.git_branch_name,
        git_sha=version.git_sha,
    )
    realm_outputs = get_pulumi_stack_outputs(stack_name=realm_name, module="realm")
    # Deliberately the realm's own, not the product's. This archive is the deployment's
    # branding, uploaded by its own operator in `setup_env.py`; the publisher of the
    # product has never seen it and must not be asked for it.
    generic_repository = realm_outputs["generic_repository"].value

    archive_name = branding_archive_name(stack_name)
    supplied = fetch_deployment_assets(
        repository=generic_repository,
        version=formatted_version,
        archive_name=archive_name,
        download_dir=os.path.join(templates_dir, "branding-archives", stack_name),
        unpacked_dir=unpacked_assets_dir(iac_folder, stack_name),
        download=download_generic_artifacts_file,
    )

    if supplied:
        print(f"info: unpacked this deployment's own assets from {archive_name}")
    else:
        print(f"info: no {archive_name} at {formatted_version}; this deployment shows "
              f"Compass Connect's own marks wherever it has not given a full URL of its own.")


def _download_artifacts_and_config(_realm_name: str, _artifacts_version: Version, _deployment_number: str):
    """
    Download the necessary configurations and artifacts.
    """

    _download_templates(
        realm_name=_realm_name,
        version=_artifacts_version,
        deployment_number=_deployment_number)

    download_frontend_bundle(
        realm_name=_realm_name,
        artifacts_version=_artifacts_version,
        deployment_number=_deployment_number
    )

    download_admin_frontend_bundle(
        realm_name=_realm_name,
        artifacts_version=_artifacts_version,
        deployment_number=_deployment_number
    )


def _prepare_env_file(
        stack_name: str,
        deployment_run_number: str,
        artifacts_version: Version):
    env_file_content_secret = get_environment_environment_variables(stack_name, artifacts_version)
    stack_configs_secret = get_environment_stack_configurations(stack_name, artifacts_version)

    # add environment variables to prepare the deployment.
    env_file_content = env_file_content_secret.value
    env_file_content += dedent(f'''\n
        ######################
        # Added by prepare.py
        ######################
        TARGET_GIT_BRANCH_NAME={artifacts_version.git_branch_name}
        TARGET_GIT_SHA={artifacts_version.git_sha}
        DEPLOYMENT_RUN_NUMBER={deployment_run_number}
        
        # Configurations used details.
        PREPARE_TIME={datetime.datetime.now(tz=datetime.timezone.utc).isoformat()}
        ENV_VARS_SECRETS_PATH={env_file_content_secret.name}
        STACK_CONFIG_SECRET_PATH={stack_configs_secret.name}
        ''')
    env_file_path = os.path.join(iac_folder, f".env.{stack_name}")
    with open(env_file_path, "w", encoding="utf-8") as file:
        file.write(env_file_content)

    print(f"Environment vars written to file: {env_file_path}")

    return env_file_path


def _prepare_environment_deployment(*,
                                    environment: Environment,
                                    deployment_run_number: str,
                                    artifacts_version: Version,
                                    skip_validation: bool = False):
    """
    Prepares the deployment of an environment
     -> creating the required yaml files for the environment in the sub iac-projects,
     -> and the .env file for the environment.
    """

    print(f"info: Preparing environment: {environment.stack_name}")

    # 1. Download the configs/Environment variables
    print("info: Downloading the configurations and environment variables")
    stack_configs_secret = get_environment_stack_configurations(environment.stack_name, artifacts_version)
    stack_configs = StackConfigs.from_dict(environment, yaml.safe_load(stack_configs_secret.value))

    env_file_path = _prepare_env_file(
        environment.stack_name,
        deployment_run_number,
        artifacts_version,
    )

    # 2. Compare the configs with the templates.

    # This environment's own asset files, if it uploaded any. Fetched per environment rather
    # than per realm: two environments of one realm can be branded differently, and a staging
    # environment carrying production's logos would be the obvious way to find that out.
    _download_branding_assets(
        realm_name=environment.realm_name,
        stack_name=environment.stack_name,
        version=artifacts_version,
    )

    env_vars_template = dotenv_values(os.path.join(base_templates_dir, "env.template"))

    # Remove keys that are added by prepare.py
    env_values = dotenv_values(env_file_path)
    for key in environment_variables_added_by_the_script:
        env_values.pop(key)

    stack_config_template_value = get_file_as_string(os.path.join(base_templates_dir, "stack_config.template.yaml"))
    stack_config_template = yaml.safe_load(stack_config_template_value)

    # Validate both configurations together and report everything at once. They used to be
    # checked one after the other, each stopping at its first fault, so an operator filling
    # these in for the first time learned about one missing value per attempt - and each
    # attempt is a round trip through the secret manager.
    #
    # Do not use strict comparison to allow for additional keys in the actual configs (stack config and env).
    # Preventing new keys can hinder development. If a required key is missing from the environment secrets or stack config,
    # deployments may break when merging the code that introduces it.
    # Additionally, if a developer adds the key before merging, it could block other code from being merged until their changes are included,
    # creating unnecessary pressure.
    if skip_validation:
        print("warning: skipping configuration validation (--skip-validation). An invalid "
              "value will surface as a cloud failure partway through the deployment instead.")
    else:
        problems = collect_template_problems(
            template=stack_config_template, actual_cfg=stack_configs.raw_config, parent="stack config")
        problems += collect_template_problems(
            template=env_vars_template, actual_cfg=env_values, parent="env")
        problems += find_placeholder_values(env_values, label="env")

        # Only reach for the databases once the values themselves look sane; connecting
        # with a placeholder for a hostname produces a worse message than naming it did.
        if not problems:
            print("info: checking the databases and the taxonomy model...")
            problems += run_live_checks(env_values)

        if not report_problems(problems, subject=f"the configuration for {environment.stack_name}"):
            raise ValueError(
                f"The configuration for {environment.stack_name} is not deployable - see the problems above.")

    # 2. Save the modules yaml configs.
    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.ENVIRONMENT,
        content=stack_configs.environment.config)

    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.DNS,
        content=stack_configs.dns)

    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.AUTH,
        content=stack_configs.auth)

    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.BACKEND,
        content=stack_configs.backend)

    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.FRONTEND,
        content=stack_configs.frontend)

    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.ADMIN_FRONTEND,
        content=stack_configs.admin_frontend)

    write_config_to_pulumi_yaml_file(
        stack_name=environment.stack_name,
        module=IaCModules.COMMON,
        content=stack_configs.common)

    print(f"Environment deployment prepared: {environment.stack_name}")


def _main(*, realm_name: str, env_name: str, env_type: EnvironmentTypes, target_git_branch: str,
          target_git_sha: str, skip_validation: bool = False):
    # get all the required stacks to prepare matching the criteria.

    # Get the environments that match the selection criteria.
    targeted_environments: list[Environment] = find_environments(realm_name=realm_name,
                                                                 environment_name=env_name,
                                                                 environment_type=env_type)

    if len(targeted_environments) == 0:
        print(f"error: No environments found to prepare for the given selection criteria "
              f"environment_name: {realm_name}, environment_type: {env_name} "
              f"in realm: {env_type}")
        exit(1)

    # Download the artifacts and configurations for version to be deployed.
    target_version = Version(
        git_branch_name=target_git_branch,
        git_sha=target_git_sha
    )
    # Generate a random deployment id and store it in the environment variables.
    # This ensures the relevant artifacts and configurations are downloaded
    # and prepared for the correct deployment run, if different deployments occur concurrently,
    deployment_number = uuid.uuid4().__str__()

    print(f"Preparing the deployment of version: {target_version}, deployment number: {deployment_number}")
    _download_artifacts_and_config(realm_name, target_version, deployment_number)

    # 2.3 prepare the deployment of each environment in the target list.
    for environment in targeted_environments:
        _prepare_environment_deployment(
            environment=environment,
            deployment_run_number=deployment_number,
            artifacts_version=target_version,
            skip_validation=skip_validation)


if __name__ == "__main__":
    # enable_debugger(5678)
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawTextHelpFormatter,
        description="Prepares deployment of environment(s)"
    )

    # add the arguments to select multiple environments
    # a) by realm name and environment name
    # b) by realm name and environment type.
    add_select_environments_arguments(parser=parser)

    version_group = parser.add_argument_group(
        title="Artifacts/Configuration version",
        description="- The inputs will be used to construct artifacts/config version ie: <branch-name>.<git-sha>.\n"
                    "- Where some characters have been escaped to comply to naming conventions in the artifacts "
                    "repositories and secret IDs")

    version_group.add_argument(
        "--target-git-branch",
        type=str,
        required=True,
        default=MAIN_SECRET_VERSION,
        help=f"The target branch name. Default: {MAIN_SECRET_VERSION}"
    )

    version_group.add_argument(
        "--target-git-sha",
        type=str,
        required=True,
        help="The target git sha"
    )
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Do not validate the configuration, and do not open the databases it names.\n"
             "For working offline only: an invalid value then surfaces as a cloud failure\n"
             "partway through the deployment rather than here, in seconds."
    )

    args = parser.parse_args()
    _main(realm_name=args.realm_name,
          env_name=args.env_name,
          env_type=args.env_type,
          target_git_branch=args.target_git_branch,
          target_git_sha=args.target_git_sha,
          skip_validation=args.skip_validation)
