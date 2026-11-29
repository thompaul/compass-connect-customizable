> **Phase-1 deployment customisation — pending reconciliation.**
> This is the phase-1 customisation guide, written against the deployment-independence
> work. Upstream has since reorganised customisation into the topic pages beside this
> file (`modules.md`, `texts.md`, `branding.md`, `languages.md`, `reference.md`, …).
> The two overlap heavily and should be folded together; the deployment-side sections
> here — writing a configuration file, applying it to a deployment, applying it locally,
> and multi-language documents — have no upstream equivalent yet, which is why this is
> kept whole rather than dropped.

# Compass Connect Customisation Guide

This guide documents which parts of a Compass Connect deployment can be customised.
All options are defined in [`config/default.json`](default.json), which is the source of truth for available settings.

The configuration is organized into the following sections:

- **branding** — Application name, logos, colors, illustrations, and SEO metadata
- **auth** — Authentication behavior
- **cv** — CV feature availability
- **skillsReport** — Skills report branding, formats, and content
- **i18n** — Language and locale settings
- **analytics** — Google Analytics 4 and Google Tag Manager integration
- **faq** — Tutorial video URL
- **sensitiveData** — User data collection fields

Only options exposed in these sections are customizable. Core application logic, workflows, and page layouts are fixed.

## What you inherit if you set nothing

Every value below is optional, and nothing you leave unset belongs to another organisation.
A deployment that configures nothing calls itself Compass Connect, shows the product's own
marks, credits no funders, offers no contact address, reports to no analytics property, and
says plainly on its legal pages that it has not published any. That is deliberate: the
alternative is a deployment that looks finished while presenting itself as somebody else.

Two consequences worth knowing before you deploy:

- **Your privacy policy and terms of use are yours to write.** Until you supply them, both
  pages tell your users so. They are files you put in your own configuration directory — see
  **Legal Documents** — not a change to the product.
- **The sector knowledge hub and the FAQ are off** until you ask for them. Both carried one
  country's content to every deployment, so neither is something you get by not deciding.

## App Name & Tab Title

- `branding.appName` — name displayed throughout the application
- `branding.country` — country name shown in dashboard (e.g. "opportunities in Kenya"); defaults to "your country" when unset
- `branding.browserTabTitle` — text shown in the browser tab

## SEO Metadata

- `branding.metaDescription` — search engine description
- `branding.seo.name` — site name for search results
- `branding.seo.url` — public application URL
- `branding.seo.image` — image used for social sharing
- `branding.seo.description` — detailed SEO description

## Logos & Icons

Put your files in an `assets/` directory beside your `.env` and stack config, and reference
them by the path they have inside it:

```
config-dir/
  .env.<realm>.<env>
  stack_config.<realm>.<env>.yaml
  horizonte.json
  assets/
    horizonte-logo.svg
    icons/favicon.svg
```

```json
"assets": { "logo": "/horizonte-logo.svg", "favicon": "/icons/favicon.svg" }
```

`setup_env.py` uploads that directory to your realm's artifact repository, and the deployment
unpacks it over the frontend bundle before uploading to your bucket. A file of yours replaces
one that shipped under the same name, so you can override an illustration as well as add one.
Nothing is committed to Tabiya's repository, and changing an asset costs a redeploy rather
than a rebuild.

A full `https://` URL to an asset you host yourself also works, anywhere a path does.

One name inside `assets/` is reserved: `content/` holds the documents the interface *reads* —
your privacy policy, terms of use and FAQ — rather than files it links to by URL. See **Legal
Documents** and **FAQ**.

Images, fonts, icons and text are accepted, up to 25 MB for the directory as a whole — these
files are served to every visitor on every page load. Anything else is refused by name when
you run `setup_env.py`, rather than quietly becoming public static content.

- `branding.assets.logo` — main logo
- `branding.assets.darkLogo` — logo variant used on light backgrounds
- `branding.assets.favicon` — browser tab icon
- `branding.assets.appIcon` — app icon (mobile / PWA)
- `branding.assets.chatAvatar` — AI assistant avatar shown in the chat interface

Unset, each of these falls back to the Compass Connect mark of the same kind, which ships in
the bundle. Nothing falls back to a partner's logo.

## Footer

- `branding.partnerLogos` — the funders and partners credited in the footer, as a list of
  entries taking `src`, `alt`, and optional `width` / `height`. Unset, the footer credits
  nobody: a deployment shows the organisations it names and no others.
- `branding.contactEmail` — the address behind the footer's "Contact" link. Unset, the link
  is not shown, rather than pointing your users at somebody else's inbox.
- `branding.footerAttribution` — one line naming whoever runs and funds this deployment, for
  example "Offered by the Ministry of Labour in partnership with …". Unset, the footer
  credits Compass Connect. This line is plain text and is not translated; if you serve
  several languages and need it translated, leave it unset for now.

## Illustrations

`branding.illustrations` controls the images shown across key pages.
Each value can be a plain path (`"/image.ext"`) or an object with `src`, `width`, and `height`
when you also want to control the display size.

- `loginHero` — large hero image on the login page
- `loginFeature1`, `loginFeature2`, `loginFeature3` — three feature images on the login page
- `homeHero` — hero image on the home page
- `homeHeroIllustrationPosition` — `center` or `edge`, controls the hero alignment
- `careerReadinessHero` — hero image on the career readiness page
- `authShapesBackground` — decorative background pattern on auth pages
- `dashboardShapesBackground` — decorative background pattern on the dashboard

## Colors

The application has seven brand colors. Each controls a specific region of the UI.

<img src="theme-colors.jpg" width="480" alt="Compass Connect brand colors" />

All color keys live under `branding.theme` in the config file.
colors are defined as space-separated RGB values, for example `"0 255 145"`.
This format lets the application generate transparency variants automatically.

- `brand-primary` — primary action buttons and key interactive elements
- `brand-secondary` — section headers and feature cards
- `brand-tertiary` — subtle backgrounds and lower-emphasis areas
- `brand-quaternary` — specific card backgrounds
- `brand-accent` — tag chips and inline highlights
- `brand-neutral` — navigation bar
- `brand-highlight` — skill tags and programme chips

Each color supports four variants by appending a suffix:
`(none)` for the main value, `-light`, `-dark`, and `-contrast-text`.
If only the main value is set the others are derived automatically.

After changing colors, verify text contrast meets WCAG AA
(4.5 : 1 for body text, 3 : 1 for large text) using the
[WebAIM Contrast Checker](https://webaim.org/resources/contrastchecker/).

## Languages & Translations

**Declare your locales once.** The language menu and the agent's conversational support are
built from the same list, so they cannot be told different things:

```json
"i18n": {
  "defaultLocale": "pt-MZ",
  "locales": [
    { "locale": "pt-MZ", "dateFormat": "DD/MM/YYYY" },
    { "locale": "en-US", "dateFormat": "YYYY/MM/DD" }
  ]
}
```

- `defaultLocale` — the language a new user sees. It has to be one of the locales below; a
  default nobody can select is refused when you run the injector.
- `locales` — every language this deployment offers, in menu order. `dateFormat` is the
  agent's; it defaults to `YYYY/MM/DD`.

This was previously two settings in two shapes — `i18n.ui` for the browser and
`i18n.conversation` for the backend — which nothing compared. A locale could be in the menu
and missing from the agent, and that is exactly what happened: `ny-ZM` was selectable in the
interface while the backend could not converse in it, and the partner runbook carried a line
telling operators not to choose it. The old shape is now refused rather than silently
producing nothing.

### Which locales are available

`en-US`, `en-GB`, `es-ES`, `es-AR`, `sw-KE`, `pt-MZ`. Every one of them works in all three
tiers; `iac/test_locales.py` fails the build if that stops being true.

`ny-ZM` is translated in the interface and **not offered**, because the agent has no
conversational support for Chichewa. It stays in the code so that re-enabling it is one line
once the backend can hold the conversation.

### Adding or Translating a Language

Translating the interface is not the same as adding a language. The interface strings live in
`frontend-new/src/i18n/locales/<locale>/translation.json`; the agent's conversational ability
is prompts and per-language guidance in the backend, and learning content exists in fewer
languages still. A language is available when all three are true — which is what the gate
above enforces, so a half-finished language fails a test rather than reaching users.

## Localizing for Your National Context

Beyond UI translations, Compass Connect can be adapted to fit your program's labor market realities and educational context. Each major module has configurable options and specific information requirements from the implementing team.

### Build Your Profile (Skills Elicitation Agent)

The core Compass agent can be optimized for efficient, context-relevant skills elicitation:

- **Skills taxonomy** — Choose or build a localized taxonomy that best fits your labor market realities (e.g., the KESCO taxonomy in Kenya, national occupation standards in Zambia).
- **Employment types** — Configure and sequence the types of work/employment most relevant to ask your users.
- **Probing depth** — Adapt the extent to which the agent probes into tasks under a work experience.
- **Job preferences** — Turn on/off asking about job preferences.
- **CV upload & skills report** — Turn on/off CV upload and change skills report formatting options (see [CV Upload](#cv-upload) and [Skills Report](#skills-report)).

> **Information required**: National occupational taxonomy or standards to enable a localized skills taxonomy behind the agent.
>
> **Effort**: High — taxonomy localization requires dedicated research capacity.

### Career Readiness Learning Modules

The Job Readiness Learning Modules are designed for easy content and tutoring method adaptation:

- **Tutoring style** — Adapt system prompts to change tutoring styles (default is Scaffolded Socratic tutoring).
- **Module progression** — Turn on/off sequential module progression dependent on "passing".
- **Quizzes** — Turn on/off quiz-based end-of-module assessments.
- **Open support mode** — Turn on/off "Open support mode" post quiz completion.
- **Module content** — Change or add topics and lesson plans to the module list.

> **Information required**: Existing educational materials and curricula on practical or soft skills training for job readiness (e.g., in Zambia, TEVETA's Entrepreneurship course curriculum was used as content for one module).
>
> **Effort**: Low — module content is easily inserted once material is available.

### Career Explorer

The Career Explorer is optimized for adapting sectoral background content and what to spotlight:

- **Sectors** — Remove or change the sectors a user can explore, for more or less specialized guidance.
- **Priority sectors** — Choose which national priority sectors the agent nudges users to explore.
- **Sectoral data** — Ground the agent's context in nationally sourced and vetted sectoral data, training pathways, and career options.
- **Question guardrails** — Guardrail the types of user questions the agent should attempt to answer.
- **General knowledge** — Turn on/off whether the LLM uses general knowledge to answer questions.

> **Information required**: Labor market background documents (key economic sectors, national priorities, job concentration trends); national labor force survey microdata and reports; program offerings (training institutions and pathways available to users).
>
> **Effort**: Medium — may require dedicated research capacity depending on the quality of materials available.

### Job Matching

The Job Matching pipeline scrapes, classifies, and surfaces jobs to users:

- **Job sources** — Choose which job boards and aggregation sources to scrape from (e.g., gozambia.com in Zambia, or jobs provided directly by the implementing partner in Argentina).
- **Informal sources** — Explore sourcing jobs from non-traditional, informal sources such as social media channels (high development overhead).
- **Job detail columns** — Hide or unhide columns on job details visible to users.

> **Information required**: Preferred job boards and aggregation sources.
>
> **Effort**: Low.

### User Onboarding & Platform Access

- **Data collection fields** — Configure which user information fields the project wants to collect (see [Data Collection Fields](#data-collection-fields)).
- **Administrative integration** — Optionally integrate with a pre-existing administrative database of users.
- **FAQ and tutorials** — Provide non-technical onboarding guides and video tutorials accessible on the platform/FAQ (see [FAQ Video](#faq-video)).

> **Effort**: Low to medium — mostly configurable changes unless integration with an admin platform is required.

### Localization Effort Summary

| Module | Information required from implementing team | Effort |
|---|---|---|
| User Onboarding & Access | User data fields to collect; optional pre-existing admin user database; onboarding guides and tutorial videos | Low–Medium |
| Build Your Profile | National occupational taxonomy or standards for localized skills taxonomy | High |
| Career Readiness Modules | Existing curricula on job-readiness and soft skills training | Low |
| Career Explorer | Labor market background docs, labor force surveys, program and institution listings | Medium |
| Job Matching | Preferred job boards and scraping sources | Low |

## Authentication

- `auth.disableLoginCode` — remove the login code requirement
- `auth.disableRegistrationCode` — remove the registration code requirement
- `auth.disableRegistration` — make the app login-only (hides the register flow entirely)
- `auth.disableSocialAuth` — hide social login options such as Google sign-in

## Legal Documents

**A deployment that has not published legal documents says so.** Both pages render an explicit
notice telling the reader that the organisation running this deployment has not published a
privacy policy or terms of use, and to contact that organisation before providing personal
information. Nothing falls back to another party's documents: a privacy policy names the
organisation accountable for a user's data, and showing one belonging to a party that never
receives that data is a misstatement rather than a placeholder.

Supply your own the same way you supply a logo: as files in your `assets/` directory, in a
`content/` subdirectory.

```
config-dir/
  assets/
    content/
      privacy-policy.md
      terms-of-use.md
```

Each file needs a `title` in its YAML frontmatter, and `{{appName}}` anywhere in the body is
replaced with `branding.appName`, so the same document follows a rename.

Nothing is registered anywhere and nothing is rebuilt. The deployment reads the directory,
writes down what it found, and the pages ask for it by name — so adding a document is adding
a file, and correcting one is replacing a file and deploying again. See **Documents in more
than one language** below for the naming when you have translations.

## Features

### CV Upload

`cv.enabled` controls whether CV functionality is available in the application.
Set to `true` to enable or `false` to disable.
When disabled, all CV-related UI elements are hidden and CV APIs are not registered.

### Skills Report

- `skillsReport.logos` — one or more logos displayed in generated reports (supports separate sizing for DOCX and PDF). Unset, the report carries your deployment's own logo and nothing else
- `skillsReport.downloadFormats` — available download formats: `pdf`, `docx`, or both
- `skillsReport.report.summary.show` — show or hide the summary section
- `skillsReport.report.experienceDetails.title` — show or hide the experience title
- `skillsReport.report.experienceDetails.companyName` — show or hide the company name
- `skillsReport.report.experienceDetails.dateRange` — show or hide the date range
- `skillsReport.report.experienceDetails.location` — show or hide the location

## Analytics

Compass Connect supports Google Analytics 4 (GA4) via Google Tag Manager (GTM).

Tracking is **off by default and no identifiers are shipped**. Supply your own before
enabling it — an inherited container id sends your users' behaviour to whoever owns that
property, and nothing in the interface would show it.

- `analytics.enabled` — enable or disable tracking in the frontend
- `analytics.gtmContainerId` — GTM container ID (for example `GTM-XXXXXXX`)
- `analytics.ga4PropertyId` — GA4 property ID
- `analytics.ga4MeasurementId` — GA4 measurement ID (for example `G-XXXXXXX`)

For full setup, see the [Analytics Setup Guide](ANALYTICS_SETUP.md).

## Data Collection Fields

`sensitiveData.fields` configures the personal data form shown to users after registration.
Each field supports visibility, required/optional, type (free text or choices), validation, and per-language labels.

For the full schema and examples, see the
[Sensitive Data Fields Configuration Guide](../frontend-new/sensitive-data-fields-config.md).

## Sector Knowledge Hub

`knowledgeHub.enabled` — off unless you ask for it, in both tiers. The hub is a catalogue of
one country's accredited institutions, programmes and critical skills, with that country's
maps and editorial. A deployment that leaves it off serves no sector route, shows no
navigation entry and offers no module card for it.

`knowledgeHub.sectors` — which sector pages appear, in the order you list them. Which sectors
a deployment showed used to be a lookup on its product name, whose documented fallback was to
show *all* of them — so a new deployment turning the hub on inherited another country's entire
catalogue without choosing any of it.

```json
"knowledgeHub": { "enabled": true, "sectors": ["agriculture-pathway", "mining-pathway"] }
```

The pages themselves are still that country's content — the prose, the employer lists, the
maps. Making them something you can author is the next phase's work; for now the choice is
whether to show them.

## FAQ

**The FAQ appears only where the deployment has one.** Write one by putting `faq.md` in
`assets/content/`, the same place your legal documents go. Without it there is no FAQ page, no
navigation entry and no link to one from the sign-in pages — the route does not exist.

This used to be keyed by *locale alone* — no product, no configuration, nothing to override —
so every deployment served the same forty-odd paragraphs describing one programme, its
country, its ministry and its funder, in whichever of seven languages the reader had chosen.

The document's structure carries its layout:

- `## 1. Getting started` — a numbered section. The number is yours; the contents list follows
  the order of the file.
- `### Does it cost anything?` — a question inside that section, with its answer underneath.
- A section whose body has no `###` questions is rendered as prose.
- Section **10** is rendered as the troubleshooting checklist, wherever you put it.

`faq.tutorialVideoUrl` — URL of a tutorial video embedded in the FAQ page, if you have one.

## Documents in more than one language

A document name is `<kind>.md` or `<kind>.<locale>.md`, where the kind is one of
`privacy-policy`, `terms-of-use` or `faq`:

```
assets/content/
  privacy-policy.md            served to anyone with no closer match
  privacy-policy.es-ES.md      served to a reader who has selected Spanish (Spain)
  faq.en-GB.md
  faq.sw-KE.md
```

A reader is given the exact locale if you published it, then any document in the same
language, then one with no locale in its name, then whatever there is — and that last step is
written to the browser console, because the only fix for it is publishing the translation.

Two things are refused rather than ignored, when you run `setup_env.py` or inject locally:

- a name that is not one of the above, such as `privacy_policy.md`. It would be uploaded,
  served, and never asked for — you would see the "not published" page with your own document
  sitting in the bucket one URL away, and nothing anywhere would say why;
- a document written for a locale that is not in `i18n.locales`. Nobody could select the
  language it is in.

## Writing your own configuration file

1. Create a file named for your deployment — `config/horizonte.json`, say. Do **not** copy
   `default.json`; a copy is a fork, and it stops you inheriting anything the product improves.
2. Put in it only what differs from the defaults. Your file is layered over `default.json`,
   key by key:
   - objects merge, so changing one theme colour is one line, not thirty;
   - arrays and plain values replace, so `partnerLogos` is exactly the list you give;
   - `null` removes something the defaults provide.
3. Keep it with your deployment, not in this repository. A real deployment's configuration
   committed here is how `njira.json` came to exist, and why it has been removed.

```json
{
  "branding": {
    "appName": "Horizonte",
    "country": "Mozambique",
    "theme": { "brand-primary": "27 79 114" },
    "assets": { "logo": "/horizonte-logo.svg" },
    "contactEmail": "ola@horizonte.example"
  },
  "i18n": { "ui": { "defaultLocale": "pt-MZ", "supportedLocales": ["pt-MZ", "en-US"] } }
}
```

## Applying it to a deployment

Merge it into the environment file the deployment pipeline uploads:

```bash
python3 config/inject-config.py \
  --config /path/to/horizonte.json \
  --deployment-env /path/to/config-dir/.env.<realm>.<env>
```

That file also holds your infrastructure — database URIs, project ids, OAuth credentials —
which are **not** customisation and are not in your configuration file. The injector upserts:
lines it does not own are left exactly as they are, comments and all. Run it as often as you
like; it is the configuration that is authoritative, not the env file.

Then upload and deploy as usual (`setup_env.py`, then `prepare.py`). Your branding change
costs a redeploy, not a rebuild. This is true of a change made later as well as of the first
one: the frontend bundle that is downloaded carries no deployment's identity, and everything
on this page is applied to it at deployment time.

Two things to expect when you change something that was already live:

- **Documents take effect immediately.** `content/` is served with `no-store`, so a corrected
  privacy policy does not go on showing the old text to the people who read it first.
- **Images can take up to an hour.** Logos, icons and illustrations are served with the
  bucket's default cache lifetime, which is the right trade for a file fetched on every page
  load. A hard reload shows the new one at once; a returning visitor may see the old one for
  a while.

Two things it refuses rather than letting them fail later:

- **A variable the deployment does not know.** The pipeline validates against
  `iac/templates/env.template` and reads what the template lists, so a mapping the template
  does not carry would reach nothing at all. You are told which one, by name, here.
- **A value an environment file cannot carry.** A line break has nowhere to go. Values
  containing `#` or significant whitespace are quoted for you — without that,
  `Ranked #1 by the Ministry` arrives in the browser as `Ranked`.

## Applying it locally

The same file drives a local development environment, writing the backend `.env` and the
frontend's `public/data/env.js`:

```bash
cd config
python3 inject-config.py --config horizonte.json
python3 inject-config.py --config horizonte.json --namespaces branding auth
```

Restart the frontend and backend to pick up the new values.

To see your documents locally, copy them where a local run serves them from:

```bash
cp -R /path/to/config-dir/assets/content frontend-new/public/content
```

The injector lists whatever it finds there, and refuses the same names a deployment would.
`frontend-new/public/content/` is ignored by git; remove it when you are done.

## A worked pair

`config/examples/` holds two complete, invented deployments — different names, colours, logos,
footers, languages, legal documents, and one with a FAQ and one without. They exist to be
applied one after the other against the same environment, which is the fastest way to see what
deployment-time configuration actually reaches. See `config/examples/README.md`.

## Configuration Reference

Refer to [default.json](default.json) for the complete configuration structure and all supported options.

## Important Notes

- If a configuration value is missing or contains a typo, the application will fall back to its default value
- If changes do not appear after deployment, verify the injected environment variables
- Configuration keys must match the structure in **default.json** exactly
