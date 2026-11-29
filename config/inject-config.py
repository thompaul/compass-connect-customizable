import json
import argparse
import importlib.util
import sys
import re
from pathlib import Path
from typing import Dict, Any, NamedTuple, Optional, Iterable, Tuple, Callable


def _load_branding_assets():
    """
    The deployment's own module, loaded by path.

    What a document may be called, and which names a deployment will ever ask for, is decided
    in one place and used in two: here, for the env.js a developer runs against, and in
    `prepare_frontend.py`, for the one a deployment serves. Two copies of a naming convention
    is how a document ends up working on a laptop and invisible in production.

    By path rather than as `lib.branding_assets`, because that package's __init__ imports
    pulumi, which this script has no business requiring.
    """
    path = Path(__file__).resolve().parent.parent / 'iac' / 'lib' / 'branding_assets.py'
    spec = importlib.util.spec_from_file_location('branding_assets', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DEFAULT_BACKEND_ENV_PATH = '../backend/.env'
DEFAULT_FRONTEND_ENV_PATH = '../frontend-new/public/data/env.js'

#: The shipped defaults, which a deployment's own file is layered on top of.
DEFAULT_DEFAULTS_PATH = Path(__file__).resolve().parent / 'default.json'

#: Where the deployment pipeline reads the variables it validates and uploads.
DEFAULT_ENV_TEMPLATE_PATH = Path(__file__).resolve().parent.parent / 'iac' / 'templates' / 'env.template'

class Derived(NamedTuple):
    """
    A variable computed from the configuration rather than copied out of it.

    Language is the reason this exists. It was configured twice, in two shapes: a list of
    locales for the two browser tiers, and a separate structured value carrying the default
    locale and per-locale date formats for the backend. Nothing compared them, so a locale
    could be offered in the menu and missing from the agent, which is exactly what happened.

    `namespace` is the top-level configuration key this is computed from, so `--namespaces`
    still selects it the way it selects a plain mapping.
    """
    namespace: str
    compute: Any


def _ui_locales(config):
    """
    The locales the interface offers, checked against the ones the agent can actually speak.

    Phase 1 unified these into a single declaration, because they were configured twice and
    nothing compared them: a locale could be offered in the menu and missing from the agent,
    which is what happened. Upstream declares them separately again - `i18n.ui` for the
    interface, `i18n.conversation` for the agent - which is the shape the rest of the product
    and its documentation now assume. The split is kept; the invariant is not given up. It
    moves here, from the schema into a check, so the two can still be read apart but cannot
    silently disagree.
    """
    i18n = config.get("i18n") or {}
    ui = i18n.get("ui") or {}
    conversation = i18n.get("conversation") or {}

    supported = ui.get("supportedLocales") or []
    if not supported:
        return []

    duplicates = {name for name in supported if supported.count(name) > 1}
    if duplicates:
        print(f"Error: i18n.ui.supportedLocales lists {', '.join(sorted(duplicates))} more than once.")
        sys.exit(1)

    default = ui.get("defaultLocale")
    if default and default not in supported:
        print(f"Error: i18n.ui.defaultLocale is '{default}', which is not in "
              f"i18n.ui.supportedLocales ({', '.join(supported)}). "
              "A default nobody can select is not a default.")
        sys.exit(1)

    available = [entry.get("locale") for entry in (conversation.get("available_locales") or [])
                 if isinstance(entry, dict)]
    if available:
        unspeakable = [name for name in supported if name not in available]
        if unspeakable:
            # A warning, not a refusal, and the distinction is a question nobody has settled.
            # Phase 1 treated this as the bug it had actually seen: a language offered in the
            # menu that the agent could not hold a conversation in. Reading the interface in
            # one language while conversing in another may instead be deliberate. Until the
            # product says which it is, this says so loudly and continues, because refusing
            # would reject the shipped defaults, which declare four interface languages and
            # one conversation language.
            print(f"Warning: i18n.ui.supportedLocales offers {', '.join(unspeakable)}, which "
                  "i18n.conversation.available_locales does not list. If that is not "
                  "deliberate, the menu offers a language the agent cannot converse in.")

        conversation_default = conversation.get("default_locale")
        if conversation_default and conversation_default not in available:
            print(f"Error: i18n.conversation.default_locale is '{conversation_default}', which "
                  "is not in i18n.conversation.available_locales.")
            sys.exit(1)

    return supported


def derive_supported_locales(config):
    """The locales the interface offers, validated. Kept as a name because callers use it."""
    return _ui_locales(config) or None


BACKEND_ENV_MAP: Dict[str, str] = {
    'GLOBAL_PRODUCT_NAME': 'branding.appName',

    # i18n
    "BACKEND_LANGUAGE_CONFIG": "i18n.conversation",


    # Invitation Codes
    "GLOBAL_DISABLE_REGISTRATION_CODE": "auth.disableRegistrationCode",

    # CV Upload
    "GLOBAL_ENABLE_CV_UPLOAD": "cv.enabled",

    # Sector knowledge hub
    "GLOBAL_ENABLE_KNOWLEDGE_HUB": "knowledgeHub.enabled",

    # Voice input and read aloud
    "BACKEND_SPEECH_TO_TEXT_CONFIG": "speech.speechToText",
    "BACKEND_TEXT_TO_SPEECH_CONFIG": "speech.textToSpeech",

    # Add more backend env vars here
}

FRONTEND_ENV_MAP: Dict[str, str] = {
    'GLOBAL_PRODUCT_NAME': 'branding.appName',
    'GLOBAL_COUNTRY_NAME': 'branding.country',
    'FRONTEND_BROWSER_TAB_TITLE': 'branding.browserTabTitle',
    'FRONTEND_META_DESCRIPTION': 'branding.metaDescription',
    'FRONTEND_LOGO_URL': 'branding.assets.logo',
    'FRONTEND_DARK_LOGO_URL': 'branding.assets.darkLogo',
    'FRONTEND_FAVICON_URL': 'branding.assets.favicon',
    'FRONTEND_APP_ICON_URL': 'branding.assets.appIcon',
    'FRONTEND_CHAT_AVATAR_URL': 'branding.assets.chatAvatar',
    'FRONTEND_PARTNER_LOGOS': 'branding.partnerLogos',
    'FRONTEND_CONTACT_EMAIL': 'branding.contactEmail',
    'FRONTEND_FOOTER_ATTRIBUTION': 'branding.footerAttribution',
    'FRONTEND_FAQ_TUTORIAL_VIDEO_URL': 'faq.tutorialVideoUrl',
    'FRONTEND_ILLUSTRATIONS': 'branding.illustrations',
    'FRONTEND_THEME_CSS_VARIABLES': 'branding.theme',
    'FRONTEND_SEO': 'branding.seo',

    # Skills report
    "FRONTEND_SKILLS_REPORT_OUTPUT_CONFIG": "skillsReport",

    # Add more frontend env.js keys here

    # Invitation Codes
    "GLOBAL_DISABLE_LOGIN_CODE": "auth.disableLoginCode",
    "GLOBAL_DISABLE_REGISTRATION_CODE": "auth.disableRegistrationCode",
    "FRONTEND_DISABLE_REGISTRATION": "auth.disableRegistration",
    "FRONTEND_DISABLE_SOCIAL_AUTH": "auth.disableSocialAuth",

    # CV Upload
    "GLOBAL_ENABLE_CV_UPLOAD": "cv.enabled",

    # Sector knowledge hub
    "GLOBAL_ENABLE_KNOWLEDGE_HUB": "knowledgeHub.enabled",
    "FRONTEND_KNOWLEDGE_HUB_SECTORS": "knowledgeHub.sectors",

    # Modules ("FRONTEND_DISABLED_MODULES" is derived, see disabled_modules)
    "FRONTEND_HIDE_PROGRAM_SKILLS": "modules.hideProgramSkills",

    # i18n
    "FRONTEND_DEFAULT_LOCALE": "i18n.ui.defaultLocale",
    "FRONTEND_SUPPORTED_LOCALES": "i18n.ui.supportedLocales",
    "FRONTEND_LOCALE_TEXT_OVERRIDES": "i18n.ui.localeTextOverrides",

    # Sensitive data Fields
    "FRONTEND_SENSITIVE_DATA_FIELDS": "sensitiveData.fields",

    # Analytics
    "FRONTEND_GTM_CONTAINER_ID": "analytics.gtmContainerId",
    "FRONTEND_GTM_ENABLED": "analytics.enabled",
}



def _enabled_locales(feature: Dict[str, Any]) -> list[str]:
    """The locales of an enabled feature: a list of locales (speech-to-text), or the enabled keys of an object of
    settings per locale (text-to-speech)."""
    if not feature.get('enabled'):
        return []
    locales = feature.get('locales') or []
    if isinstance(locales, dict):
        return sorted(locale for locale, settings in locales.items() if isinstance(settings, dict) and settings.get('enabled'))
    return sorted(locale for locale in locales if isinstance(locale, str))


def frontend_speech_config(config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The part of the `speech` section the frontend needs: the switches, the enabled locales and the limits it applies.
    The rest (voices, prompts, regions, models) stays in the backend."""
    speech = config.get('speech')
    if not isinstance(speech, dict):
        return None
    speech_to_text = speech.get('speechToText') or {}
    text_to_speech = speech.get('textToSpeech') or {}
    return {
        'speechToText': {
            'enabled': bool(speech_to_text.get('enabled')),
            'locales': _enabled_locales(speech_to_text),
            **({'maxRecordingSeconds': speech_to_text['maxRecordingSeconds']}
               if 'maxRecordingSeconds' in speech_to_text else {}),
        },
        'textToSpeech': {
            'enabled': bool(text_to_speech.get('enabled')),
            'locales': _enabled_locales(text_to_speech),
            **({'maxTextBytes': text_to_speech['maxTextBytes']} if 'maxTextBytes' in text_to_speech else {}),
        },
    }


# Frontend env.js keys computed from the config rather than copied from one path: (namespace, function of the config).
# A function returning None leaves the key as it is.
def disabled_modules(config: Dict[str, Any]) -> list:
    """
    The modules this deployment does not offer.

    `modules.disabled` says which ones the interface hides. The knowledge hub also has its own
    switch, which says something else: whether the deployment provisions and serves the hub's
    content at all. A deployment that serves no hub content must not offer the module either -
    a card leading to a page with nothing behind it reads as a broken product. The two are
    reconciled once, here, rather than being read separately by the browser, so there is a
    single answer to which modules a deployment offers.
    """
    disabled = list((config.get("modules") or {}).get("disabled") or [])
    hub_enabled = (config.get("knowledgeHub") or {}).get("enabled")
    if hub_enabled is False and "knowledge_hub" not in disabled:
        disabled.append("knowledge_hub")
    return disabled


FRONTEND_DERIVED_ENV_MAP: Dict[str, Tuple[str, Callable[[Dict[str, Any]], Any]]] = {
    "FRONTEND_SPEECH_CONFIG": ("speech", frontend_speech_config),
    "FRONTEND_DISABLED_MODULES": ("modules", disabled_modules),
}

FRONTEND_JSON_FIELDS = {
    'FRONTEND_THEME_CSS_VARIABLES',
    'FRONTEND_SEO',
    'FRONTEND_SKILLS_REPORT_OUTPUT_CONFIG',
    'FRONTEND_SUPPORTED_LOCALES',
    'FRONTEND_SENSITIVE_DATA_FIELDS',
    'FRONTEND_ILLUSTRATIONS',
    'FRONTEND_PARTNER_LOGOS',
    'FRONTEND_KNOWLEDGE_HUB_SECTORS',
    'FRONTEND_CONTENT_DOCUMENTS',
    'FRONTEND_DISABLED_MODULES',
    'FRONTEND_LOCALE_TEXT_OVERRIDES',
    'FRONTEND_SPEECH_CONFIG',
    # Add more JSON.stringify fields here
}

# JSON fields whose value in the config is complete: it replaces the one in env.js instead of being merged into it.
# The text overrides are the whole list of a deployment's texts, so removing one (or all, with {}) restores the
# bundled wording. Fields missing from the config keep their value either way.
FRONTEND_REPLACED_JSON_FIELDS = {
    'FRONTEND_LOCALE_TEXT_OVERRIDES',
    'FRONTEND_SPEECH_CONFIG',
}


def deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    """
    Layer one configuration over another.

    Dictionaries merge key by key so a deployment's file carries only what differs from the
    shipped defaults - a theme with two colours changed is two colours, not thirty. Lists and
    scalars replace wholesale, because a partial list is never what anybody means. An explicit
    `null` deletes the key, which is the only way to say "not this one" about something the
    defaults provide.
    """
    merged = dict(base)
    for key, value in overlay.items():
        if value is None:
            merged.pop(key, None)
        elif isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def load_layered_config(defaults_path: Optional[Path], config_paths: Iterable[Path]) -> Dict[str, Any]:
    """
    The shipped defaults first, then each deployment file in the order given.

    Keeping the two apart is the point: the defaults can be updated with the product without
    overwriting anybody's choices, because nobody's choices are stored in them.
    """
    config: Dict[str, Any] = {}
    if defaults_path is not None:
        config = read_json(defaults_path)
    for path in config_paths:
        config = deep_merge(config, read_json(path))
    return config


def read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        print(f"Error: Config file not found at '{path}'")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in config file: {e}")
        sys.exit(1)


def get_by_dotted_path(obj: Any, dotted_path: str) -> Any:
    """Resolve a dotted path like 'branding.assets.logo' in a dict-like object."""
    current = obj
    for part in dotted_path.split('.'):
        if current is None:
            return None
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def coerce_env_value(value: Any) -> Optional[str]:
    """Coerce values for .env writing."""
    if value is None:
        return None
    if isinstance(value, bool):
        # Backend env conventions vary; keep simple true/false
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        v = value.strip()
        return v if v != '' else None

    # For dict/list: store JSON (ensure_ascii=False preserves unicode characters like accented letters)
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)

    return str(value)


def build_env_updates(config: Dict[str, Any], mapping: Dict[str, str], namespaces: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Build env var updates based on selected namespaces.

    If namespaces is provided, only mapping entries whose dotted-path starts with one of them are applied.
    """
    selected = set(namespaces) if namespaces else None

    # Validated here rather than at a call site, so the check runs wherever configuration is
    # turned into environment variables. The locales are now declared in two parts again,
    # `i18n.ui` and `i18n.conversation`; this is what stops the two disagreeing.
    if (selected is None or 'i18n' in selected) and (config.get('i18n') or {}):
        _ui_locales(config)

    updates: Dict[str, Any] = {}
    for env_key, source in mapping.items():
        if isinstance(source, Derived):
            if selected is not None and source.namespace not in selected:
                continue
            value = source.compute(config)
        else:
            if selected is not None and source.split('.', 1)[0] not in selected:
                continue
            value = get_by_dotted_path(config, source)
        if value is None:
            continue
        updates[env_key] = value
    return updates


def build_derived_env_updates(config: Dict[str, Any], mapping: Dict[str, Tuple[str, Callable[[Dict[str, Any]], Any]]],
                              namespaces: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Build the env var updates that are computed from the config, for the selected namespaces."""
    selected = set(namespaces) if namespaces else None

    updates: Dict[str, Any] = {}
    for env_key, (namespace, derive) in mapping.items():
        if selected is not None and namespace not in selected:
            continue
        value = derive(config)
        if value is None:
            continue
        updates[env_key] = value
    return updates


def upsert_env_lines(lines: list[str], key: str, value: str) -> list[str]:
    """Upsert a KEY=VALUE line into .env content preserving other lines."""
    new_line = f"{key}={value}\n"
    out: list[str] = []
    found = False

    for line in lines:
        if not found and line.lstrip().startswith(f"{key}="):
            out.append(new_line)
            found = True
        else:
            out.append(line)

    if not found:
        if out and not out[-1].endswith('\n'):
            out[-1] += '\n'
        out.append(new_line)

    return out


def update_backend_env(config: Dict[str, Any], env_path: Path, namespaces: Optional[Iterable[str]] = None):
    if not env_path.exists():
        print(f"Error: Backend .env file not found at '{env_path}'")
        sys.exit(1)

    updates_raw = build_env_updates(config, BACKEND_ENV_MAP, namespaces)

    if not updates_raw:
        return

    lines = env_path.read_text().splitlines(keepends=True)

    for key, raw_value in updates_raw.items():
        value = coerce_env_value(raw_value)
        if value is None:
            continue
        lines = upsert_env_lines(lines, key, value)

    env_path.write_text(''.join(lines))


# btoa() only takes Latin-1 text and the frontend decodes the base64 as UTF-8 (see getEnv in envService.ts), so values
# with other characters (e.g. "á") are wrapped to be encoded as UTF-8 first: btoa(unescape(encodeURIComponent(...))).
# ASCII values keep the plain btoa(...) form.
UTF8_WRAPPER_START = r'(?:unescape\(encodeURIComponent\(\s*)?'
UTF8_WRAPPER_END = r'(?:\)\)\s*)?'
# A double-quoted JS/JSON string, matched whole so that parentheses or commas in a text (e.g. "(paid)), study") are
# not taken for the end of the btoa(...) expression.
QUOTED_STRING = r'"(?:[^"\\]|\\.)*"'


def frontend_json_pattern(key: str, capture: bool = False) -> str:
    payload = rf'(?:{QUOTED_STRING}|[^"])*?'
    if capture:
        payload = f'({payload})'
    return (rf'(?:"{re.escape(key)}"|{re.escape(key)}):\s*btoa\(\s*{UTF8_WRAPPER_START}'
            rf'JSON\.stringify\({payload}\)\s*{UTF8_WRAPPER_END}\),')


def frontend_scalar_pattern(key: str) -> str:
    return (rf'(?:"{re.escape(key)}"|{re.escape(key)}):\s*btoa\(\s*{UTF8_WRAPPER_START}'
            rf'{QUOTED_STRING}\s*{UTF8_WRAPPER_END}\),')


def btoa_expression(js_expression: str) -> str:
    if js_expression.isascii():
        return f'btoa({js_expression})'
    return f'btoa(unescape(encodeURIComponent({js_expression})))'


def extract_existing_frontend_json_value(content: str, key: str) -> Dict[str, Any]:
    """Extract the existing JSON.stringify payload for a key in env.js"""
    pattern = frontend_json_pattern(key, capture=True)
    match = re.search(pattern, content, re.DOTALL)
    if not match:
        return {}
    try:
        return json.loads(match.group(1).strip())
    except Exception:
        return {}


def insert_before_closing_brace(content: str, new_line: str) -> str:
    content = content.rstrip()
    if content.endswith('};'):
        return content[:-2] + new_line + '};\n'
    return content + new_line


def format_frontend_replacement(key: str, raw_value: Any, existing_content: str) -> Tuple[str, int]:
    """Return (replacement_string, regex_flags)."""
    if key in FRONTEND_JSON_FIELDS:
        # Merge dicts if possible so config can override but keep existing keys
        existing = extract_existing_frontend_json_value(existing_content, key)
        if key not in FRONTEND_REPLACED_JSON_FIELDS and isinstance(raw_value, dict) and isinstance(existing, dict):
            merged = {**existing, **raw_value}
        else:
            merged = raw_value

        formatted_json = json.dumps(merged, indent=2, ensure_ascii=False).replace('\n', '\n    ')
        stringified = f'\n    JSON.stringify({formatted_json})\n  '
        return f'{key}: {btoa_expression(stringified)},', re.DOTALL

    if isinstance(raw_value, bool):
        rendered = 'true' if raw_value else 'false'
    elif raw_value is None:
        rendered = ''
    else:
        rendered = str(raw_value)

    rendered = rendered.replace('\\', '\\\\').replace('"', '\\"')
    quoted = '"' + rendered + '"'
    return f'{key}: {btoa_expression(quoted)},', 0


def local_content_documents(env_js_path: Path, config: Dict[str, Any]) -> list:
    """The documents a local run will serve, from `public/content/` beside the env.js."""
    branding_assets = _load_branding_assets()
    public_dir = env_js_path.parent.parent
    try:
        return branding_assets.content_documents(
            bundle_dir=str(public_dir),
            supported_locales=derive_supported_locales(config))
    except ValueError as refusal:
        print(f"Error: {refusal}")
        sys.exit(1)


def update_frontend_env(config: Dict[str, Any], env_js_path: Path, namespaces: Optional[Iterable[str]] = None):
    if not env_js_path.exists():
        print(f"Error: Frontend env.js file not found at '{env_js_path}'")
        sys.exit(1)

    content = env_js_path.read_text()

    # a list, as both builders read the namespaces, and an iterator can only be read once
    selected_namespaces = list(namespaces) if namespaces is not None else None
    updates = {**build_env_updates(config, FRONTEND_ENV_MAP, selected_namespaces),
               **build_derived_env_updates(config, FRONTEND_DERIVED_ENV_MAP, selected_namespaces)}

    # Not configured anywhere: worked out from the documents actually sitting in `public/`,
    # exactly as a deployment works it out from the documents it is about to upload. A
    # developer who drops their privacy policy in `public/content/` sees it, and a developer
    # who misnames it is told so here rather than three deployment steps later.
    if selected_namespaces is None or 'i18n' in selected_namespaces or 'branding' in selected_namespaces:
        updates['FRONTEND_CONTENT_DOCUMENTS'] = local_content_documents(env_js_path, config)

    if not updates:
        return

    # Clean up multiple consecutive empty lines
    content = re.sub(r'\n\n+', '\n', content)

    for key, raw_value in updates.items():
        replacement, flags = format_frontend_replacement(key, raw_value, content)

        pattern = frontend_json_pattern(key) if key in FRONTEND_JSON_FIELDS else frontend_scalar_pattern(key)

        if re.search(pattern, content, flags):
            # a function as replacement: re.sub would otherwise read the escapes of the serialized value (e.g. "\n")
            content = re.sub(pattern, lambda _match: replacement, content, count=1, flags=flags)
        else:
            content = insert_before_closing_brace(content, f'  {replacement}\n')

    env_js_path.write_text(content)


#: Whitespace followed by `#` starts a comment in an env file, so a value carrying one is
#: silently truncated at that point - "Ranked #1 in the country" becomes "Ranked". Leading and
#: trailing whitespace is dropped for the same reason. Both are survivable by quoting.
NEEDS_QUOTING = re.compile(r'\s#')


def format_deployment_env_value(key: str, value: str) -> str:
    """
    Render a value so the env file gives it back unchanged.

    Worth the care: these values are a partner's free text and their JSON, and the failure
    mode is not an error but a quietly shorter string, three deployment steps downstream.
    """
    if '\n' in value or '\r' in value:
        print(f"Error: {key} contains a line break, which an environment file cannot carry.")
        sys.exit(1)

    if NEEDS_QUOTING.search(value) or value != value.strip():
        escaped = value.replace('\\', '\\\\').replace('"', '\\"')
        return f'"{escaped}"'
    return value


def deployment_env_map() -> Dict[str, str]:
    """
    Both tiers' variables, because the deployment keeps them in one file.

    `deploy_backend.py` reads the backend's from it and `prepare_frontend.py` reads the
    frontend's; which tier a variable belongs to is their business, not this file's. The two
    maps agree wherever they overlap, and this asserts it rather than letting one win quietly.
    """
    merged = dict(BACKEND_ENV_MAP)
    for key, dotted_path in FRONTEND_ENV_MAP.items():
        existing = merged.get(key)
        if existing is not None and existing != dotted_path:
            raise ValueError(
                f"{key} is mapped to '{existing}' for the backend and '{dotted_path}' for the "
                f"frontend. One variable cannot carry two different values into one env file.")
        merged[key] = dotted_path
    return merged


def template_variables(template_path: Path) -> set:
    """Every variable the deployment's validator knows about."""
    names = set()
    for line in template_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        names.add(line.split('=', 1)[0].strip())
    return names


def update_deployment_env(config: Dict[str, Any], env_path: Path, template_path: Optional[Path],
                          namespaces: Optional[Iterable[str]] = None):
    """
    Merge the configuration into the environment file the deployment pipeline consumes.

    This file also carries the infrastructure a deployment needs - database URIs, project ids,
    OAuth credentials - which are not customisation and are not in the configuration file. So
    this upserts rather than rewrites: lines it does not own are left exactly as they are.

    Unlike the local development writers, an empty value is written rather than skipped. The
    configuration file is meant to be this deployment's declared state, and skipping an empty
    would leave a previous value in place while the file said otherwise.
    """
    if not env_path.exists():
        print(f"Error: Deployment environment file not found at '{env_path}'")
        print("       Start from iac/templates/env.template and fill in the infrastructure "
              "values first; this merges your configuration into it.")
        sys.exit(1)

    updates_raw = build_env_updates(config, deployment_env_map(), namespaces)
    if not updates_raw:
        return

    if template_path is not None and template_path.exists():
        known = template_variables(template_path)
        unknown = sorted(key for key in updates_raw if key not in known)
        if unknown:
            print(f"Error: these would be written to '{env_path.name}' and the deployment "
                  f"does not know them: {', '.join(unknown)}")
            print("       A variable the template does not list reaches nothing. Add it to "
                  "iac/templates/env.template and to the tier that reads it.")
            sys.exit(1)

    lines = env_path.read_text().splitlines(keepends=True)
    for key, raw_value in updates_raw.items():
        lines = upsert_env_lines(lines, key, format_deployment_env_value(key, coerce_env_value(raw_value) or ''))

    env_path.write_text(''.join(lines))
    print(f"Wrote {len(updates_raw)} configuration values into {env_path}")


def parse_args(argv: Optional[list[str]] = None):
    parser = argparse.ArgumentParser(
        description='Turn a configuration file into the environment variables that carry it',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Two destinations.

  A deployment - merges into the file setup_env.py uploads, leaving the infrastructure
  values in it untouched:

    python3 inject-config.py --config my-deployment.json \
        --deployment-env /path/to/config-dir/.env.myrealm.prod

  Local development - the backend .env and the frontend's runtime env.js:

    python3 inject-config.py --config my-deployment.json
    python3 inject-config.py --config my-deployment.json --namespaces branding auth

Your file is layered over the shipped defaults, so it needs to carry only what differs.
Pass --no-defaults to use it alone, or --config more than once to layer several.
        """
    )

    parser.add_argument('--config', required=True, action='append', metavar='CONFIG_FILE',
                        help='Your configuration JSON. Repeat to layer several, last wins.')
    parser.add_argument('--defaults', default=str(DEFAULT_DEFAULTS_PATH), metavar='CONFIG_FILE',
                        help='The shipped defaults your file is layered over (default: config/default.json)')
    parser.add_argument('--no-defaults', dest='defaults', action='store_const', const=None,
                        help='Use the given file or files alone, with nothing underneath them')
    parser.add_argument('--deployment-env', default=None, metavar='ENV_FILE',
                        help='Merge into a deployment environment file (.env.<realm>.<env>) '
                             'instead of writing the local development files')
    parser.add_argument('--env-template', default=str(DEFAULT_ENV_TEMPLATE_PATH), metavar='TEMPLATE',
                        help='The template to check written variable names against '
                             '(default: iac/templates/env.template)')
    parser.add_argument('--backend-env', default=DEFAULT_BACKEND_ENV_PATH, help='Path to backend .env')
    parser.add_argument('--frontend-env', default=DEFAULT_FRONTEND_ENV_PATH, help='Path to frontend env.js')
    parser.add_argument('--namespaces', nargs='*', default=None,
                        help='Only apply these top-level namespaces (e.g., branding, auth). Omit to apply all mapped keys.')

    return parser.parse_args(argv)


def main():
    args = parse_args()

    config = load_layered_config(
        Path(args.defaults) if args.defaults else None,
        [Path(path) for path in args.config],
    )

    if args.deployment_env:
        update_deployment_env(
            config,
            Path(args.deployment_env),
            Path(args.env_template) if args.env_template else None,
            args.namespaces,
        )
    else:
        update_backend_env(config, Path(args.backend_env), args.namespaces)
        update_frontend_env(config, Path(args.frontend_env), args.namespaces)

    print('Configuration injected successfully')


if __name__ == '__main__':
    main()
