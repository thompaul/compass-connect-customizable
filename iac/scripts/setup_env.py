#!/usr/bin/env python3

import os
import tempfile
import sys
import argparse
from datetime import date

from google.cloud.secretmanager import SecretManagerServiceClient, AddSecretVersionRequest, GetSecretRequest, \
    CreateSecretRequest, Secret
from google.api_core.exceptions import NotFound

# Determine the absolute path to the 'iac' directory
libs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
base_templates_dir = os.path.join(libs_dir, "templates")
# Add this directory to sys.path,
# so that we can import the iac/lib module when we run pulumi from withing the iac/scripts directory.
sys.path.insert(0, libs_dir)

from _iac_types import IaCModules
from scripts.formatters import construct_artifacts_version, construct_secret_id
from lib import get_stack_name_from, MAIN_SECRET_VERSION, ENV_VARS_SECRET_PREFIX, STACK_CONFIG_SECRET_PREFIX, Version
from lib.deployment_env import assemble, declared_secret_names, parse_env, \
    render_env, required_secret_names, secrets_in
from lib.branding_assets import ASSETS_DIRECTORY_NAME, branding_archive_name, pack_assets, \
    upload_generic_artifacts_file
from lib import get_pulumi_stack_outputs
from _common import add_select_environment_arguments, \
    write_config_to_pulumi_yaml_file, run_pulumi_up, get_realm_environment


def _upload_file_to_secret_manager(
        *,
        project_number: str,
        secret_prefix: str,
        version: Version,
        file_path: str,
        expire_time: str):
    """
    Upload the file to the secret manager.
    """

    secrets_service = SecretManagerServiceClient()

    # 1. Construct the valid secret id.
    formatted_secret_id = construct_secret_id(
        prefix=secret_prefix,
        git_branch_name=version.git_branch_name,
        git_sha=version.git_sha
    )

    full_qualified_secret_name = f"projects/{project_number}/secrets/{formatted_secret_id}"

    # 2. Check if the secret exists, otherwise create one if it is not found.
    try:
        secrets_service.get_secret(request=GetSecretRequest(
            name=full_qualified_secret_name  # type: ignore
        ))
        print(f"warning: secret:{formatted_secret_id} already exists exists, skipping creating")
    except NotFound as _e:
        # if the secret is not found, create one as part of the setup env script.
        parent = f"projects/{project_number}"
        print(f"info: creating the secret in the secret manager secret_id: {formatted_secret_id}...")
        secrets_service.create_secret(request=CreateSecretRequest(
            parent=parent,  # type: ignore
            secret_id=formatted_secret_id,  # type: ignore
            secret=Secret(  # type: ignore
                replication={
                    "automatic": {},
                },
                expire_time=None if expire_time.lower() == "never" else expire_time  # type: ignore
            )
        ))
    except Exception as e:
        print(f"error: Failed to create secret {formatted_secret_id} - {str(e)}")
        raise

    # Upload the file to the secret manager of the environment's project.
    print(f"uploading the the file to the secret manager... "
          f"secret:{formatted_secret_id} "
          f"from file path: {file_path}")

    with open(file_path, "r", encoding="utf-8") as file:
        env_file_content = file.read()

    secrets_service.add_secret_version(request=AddSecretVersionRequest(
        parent=full_qualified_secret_name,  # type: ignore
        payload={"data": env_file_content.encode("utf-8")}
    ))


def _upload_branding_assets(*, realm_name: str, stack_name: str, config_files_dir: str,
                            version: Version) -> None:
    """
    Carry the operator's own asset files to where the deployment can reach them.

    They go to the realm's generic repository, beside the frontend bundle and the templates
    that `prepare.py` already downloads from it, and at the same version as the environment
    file in Secret Manager - so a deployment pinned to a version gets the branding uploaded
    for that version.

    Supplying none is ordinary: the deployment then shows the product's own marks, which is
    what an unbranded Compass Connect is meant to look like.
    """
    assets_dir = os.path.join(config_files_dir, ASSETS_DIRECTORY_NAME)
    if not os.path.isdir(assets_dir):
        print(f"info: no {ASSETS_DIRECTORY_NAME}/ directory in {config_files_dir}; this "
              f"deployment will show Compass Connect's own marks wherever it has not given "
              f"a full URL of its own.")
        return

    formatted_version = construct_artifacts_version(
        git_branch_name=version.git_branch_name,
        git_sha=version.git_sha,
    )
    realm_outputs = get_pulumi_stack_outputs(stack_name=realm_name, module="realm")
    generic_repository = realm_outputs["generic_repository"].value

    archive_path = os.path.join(config_files_dir, branding_archive_name(stack_name))
    try:
        size = pack_assets(assets_dir, archive_path)
        print(f"info: uploading {os.path.basename(archive_path)} ({size / 1024:.0f} KB) "
              f"at {formatted_version}")
        upload_generic_artifacts_file(
            repository=generic_repository,
            file_path=archive_path,
            version=formatted_version,
        )
    finally:
        if os.path.exists(archive_path):
            os.remove(archive_path)


def _main(*, realm_name: str, env_name: str, target_git_branch: str, target_git_sha: str, config_files_dir: str,
          secrets_expire_time: str):
    stack_name = get_stack_name_from(realm_name, env_name)

    target_version = Version(
        git_branch_name=target_git_branch,
        git_sha=target_git_sha
    )

    # Make sure the environment files directory exists,
    # and the directory contains both the .env and stackconfig files for the environment.
    if not os.path.exists(config_files_dir):
        raise FileNotFoundError(f"Environment files directory {config_files_dir} does not exist.")

    env_file_path = os.path.join(config_files_dir, f".env.{stack_name}")
    if not os.path.exists(env_file_path):
        raise FileNotFoundError(f"Environment file {env_file_path} does not exist.")

    # The credentials, which the committable file does not carry. A sibling `.secrets` file, or
    # the environment, or both; a pipeline injects them as environment variables so that
    # nothing has to write them to disk beside the configuration.
    secrets_file_path = env_file_path + ".secrets"

    stack_config_file_path = os.path.join(config_files_dir, f"stack_config.{realm_name}.{env_name}.yaml")
    if not os.path.exists(stack_config_file_path):
        raise FileNotFoundError(f"Stack config file {stack_config_file_path} does not exist.")

    # 1. Get the stack configurations for the given environment.
    environment = get_realm_environment(
        realm_name=realm_name,
        environment_name=env_name)

    if not environment:
        print(f"error: Environment {stack_name} not found.")
        exit(1)

    print(f"Setting up the environment:{stack_name} ...")

    # 2. Write the environment configuration to the respective pulumi.yaml file.
    write_config_to_pulumi_yaml_file(
        stack_name=stack_name,
        module=IaCModules.ENVIRONMENT,
        content=environment.config
    )

    # 3. Run pulumi up to deploy the environment stack.
    up_results = run_pulumi_up(
        stack_name=stack_name,
        module=IaCModules.ENVIRONMENT
    )

    # 4. Assemble the environment from its two halves and upload it.
    #
    # The configuration and the credentials are separate files - or a file and a pipeline's
    # environment - so that the configuration can live in a repository. They are joined here,
    # once, on the way to Secret Manager, which is where a complete environment has always
    # gone and the only place it exists as one document.
    project_number = up_results.outputs["project_number"].value

    secret_names = declared_secret_names(base_templates_dir)
    config_values = parse_env(env_file_path)
    secret_values = parse_env(secrets_file_path) if os.path.exists(secrets_file_path) else {}

    assembled, missing = assemble(
        config_values=config_values,
        secret_values=secret_values,
        environment=dict(os.environ),
        secret_names=secret_names,
        # Declared-secret and required are different: a deployment using one LLM provider
        # leaves the others' credentials empty on purpose. The template says which is which.
        required_names=required_secret_names(base_templates_dir),
    )

    if missing:
        print(f"error: {len(missing)} credential(s) have no value. Each is declared in "
              f"iac/templates/secret-variables.txt and must come from "
              f"{os.path.basename(secrets_file_path)} or from the environment:")
        for name in missing:
            print(f"    {name}")
        exit(1)

    carried_in_config = secrets_in(config_values, secret_names)
    if carried_in_config:
        print(f"warning: {len(carried_in_config)} credential(s) are in "
              f"{os.path.basename(env_file_path)}, which is the file meant to be committable. "
              f"They are being used, and they should move to "
              f"{os.path.basename(secrets_file_path)}:")
        for name in carried_in_config:
            print(f"    {name}")

    # The one moment a complete environment exists on this machine. It is written readable
    # only by this user, into the system temporary directory rather than beside the
    # configuration, and removed as soon as it has been uploaded - including when the upload
    # fails, which is when a forgotten file is most likely to be left behind.
    handle, assembled_path = tempfile.mkstemp(prefix=f"env.{stack_name}.", suffix=".assembled")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as assembled_file:
            assembled_file.write(render_env(assembled))
        _upload_file_to_secret_manager(
            project_number=project_number,
            secret_prefix=ENV_VARS_SECRET_PREFIX,
            file_path=assembled_path,
            version=target_version,
            expire_time=secrets_expire_time
        )
    finally:
        os.remove(assembled_path)

    # 5. Upload the stack config file to the secret manager.
    _upload_file_to_secret_manager(
        project_number=project_number,
        secret_prefix=STACK_CONFIG_SECRET_PREFIX,
        file_path=stack_config_file_path,
        version=target_version,
        expire_time=secrets_expire_time
    )

    # 6. Upload this deployment's own asset files, if it has supplied any.
    _upload_branding_assets(
        realm_name=realm_name,
        stack_name=stack_name,
        config_files_dir=config_files_dir,
        version=target_version,
    )

    print(f"Environment setup completed. {stack_name} is ready to use.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawTextHelpFormatter,
        description="Sets up the given environment by \n"
                    " - running pulumi up on the environment stack and \n"
                    " - uploading config and environment variables to the secrets manager of the environment project."
    )

    # add the required arguments to select the environment to set up.
    add_select_environment_arguments(parser=parser)

    parser.add_argument(
        "--config-files-dir",
        type=str,
        required=True,
        help="The directory that contains the configuration and environment files,\n"
             "to be uploaded to the secret manager of the target environment's project.\n"
             " - The directory should contain: \n"
             "      1) .env.<REALM_NAME>.<ENV_NAME> file containing the environment variables and values.\n"
             "      2) stack_config.<REALM_NAME>.<ENV_NAME>.yaml Containing the stack config for the pulumi modules.\n"
             "      3) optionally, an assets/ directory of your own logos, icons and\n"
             "         illustrations, which are served from your deployment's own bucket.\n"
             " - It should be an absolute path or the path from the place where you are running script from."
    )

    target_version_group = parser.add_argument_group(
        title="Configuration version",
        description="The inputs will be used to construct the configuration version ie: <branch-name>.<git-sha>. \n"
                    "This is the version where the .env file and stack_config.yaml will be uploaded.\n"
                    "Also some characters will be escaped to comply to naming conventions in the secret manager")

    target_version_group.add_argument(
        "--target-git-branch",
        type=str,
        required=False,
        default=MAIN_SECRET_VERSION,
        help=f"The target branch name. Default: {MAIN_SECRET_VERSION}"
    )

    target_version_group.add_argument(
        "--target-git-sha",
        type=str,
        required=False,
        help="The target git sha"
    )

    target_version_group.add_argument(
        "--secrets-expire-time",
        type=str,
        required=True,
        help="Timestamp in UTC when the the secrets is scheduled to expire or 'never' if the secret never expires  \n"
             "If the secret already exists this will be ignored.\n"
             "Format: RFC 3339, for example 2100-01-01T09:00:00-00:00"

    )

    args = parser.parse_args()
    _main(
        realm_name=args.realm_name,
        env_name=args.env_name,
        target_git_branch=args.target_git_branch,
        target_git_sha=args.target_git_sha,
        config_files_dir=args.config_files_dir,
        secrets_expire_time=args.secrets_expire_time)
