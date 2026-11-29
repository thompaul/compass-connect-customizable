import { routerPaths } from "src/app/routerPaths";
import { getDisabledModules } from "src/envService";

/**
 * The top-level modules of the platform (the sections on the Home page), not the Career Readiness learning modules.
 * The values are also used in `FRONTEND_DISABLED_MODULES` to hide them, so do not change them.
 */
export enum PlatformModule {
  SKILLS_DISCOVERY = "skills_discovery",
  CAREER_EXPLORER = "career_explorer",
  JOB_READINESS = "job_readiness",
  KNOWLEDGE_HUB = "knowledge_hub",
  JOB_MATCHING = "job_matching",
  FAQ = "faq",
}

/**
 * How a platform module is shown on the Home page and where it leads.
 */
export interface PlatformModuleConfig {
  id: PlatformModule;
  labelKey: string;
  descriptionKey: string;
  route: string;
  disabled?: boolean;
  /**
   * The id of the next top-level module to suggest when this module completes.
   * Leave undefined if there is no automatic handoff.
   */
  nextModuleId?: PlatformModule;
}

/**
 * The default set of modules that are always available on the Home page.
 */
const DEFAULT_MODULES: PlatformModuleConfig[] = [
  {
    id: PlatformModule.SKILLS_DISCOVERY,
    labelKey: "home.modules.skillsDiscovery",
    descriptionKey: "home.modules.skillsDiscoveryDesc",
    route: routerPaths.SKILLS_INTERESTS,
    nextModuleId: PlatformModule.CAREER_EXPLORER,
  },
  {
    id: PlatformModule.CAREER_EXPLORER,
    labelKey: "home.modules.careerExplorer",
    descriptionKey: "home.modules.careerExplorerDesc",
    route: routerPaths.CAREER_EXPLORER,
  },
  {
    id: PlatformModule.JOB_READINESS,
    labelKey: "home.modules.jobReadiness",
    descriptionKey: "home.modules.jobReadinessDesc",
    route: routerPaths.CAREER_READINESS,
    nextModuleId: PlatformModule.KNOWLEDGE_HUB,
  },
  {
    id: PlatformModule.KNOWLEDGE_HUB,
    labelKey: "home.modules.knowledgeHub",
    descriptionKey: "home.modules.knowledgeHubDesc",
    route: routerPaths.KNOWLEDGE_HUB,
  },
  {
    id: PlatformModule.JOB_MATCHING,
    labelKey: "home.modules.jobMatching",
    descriptionKey: "home.modules.jobMatchingDesc",
    route: routerPaths.JOB_MATCHING,
  },
  {
    // the help page: not a step of the journey, so no module hands off to it
    id: PlatformModule.FAQ,
    labelKey: "nav.needHelp",
    descriptionKey: "faq.lede",
    route: routerPaths.FAQ,
  },
];

// Unknown ids already warned about, so a misconfigured deployment logs each one once and not on every render.
const warnedUnknownModuleIds = new Set<string>();

/**
 * The modules this deployment offers, without the ones disabled for it
 * (`FRONTEND_DISABLED_MODULES`, which the knowledge hub's own switch feeds into).
 *
 * A module that leaves the list must not be advertised either: a card leading to a page that
 * is not registered is a 404 the visitor reads as a broken product rather than as a module
 * nobody turned on.
 *
 * `nextModuleId` is repaired in the same pass, whichever way a module left: career readiness
 * hands off to the knowledge hub, and a handoff to a module that is not there would strand
 * whoever completed it.
 */
export const getEnabledModules = (): PlatformModuleConfig[] => {
  const disabledModuleIds = getDisabledModules();
  disabledModuleIds
    .filter((id) => !DEFAULT_MODULES.some((module) => module.id === id) && !warnedUnknownModuleIds.has(id))
    .forEach((id) => {
      warnedUnknownModuleIds.add(id);
      console.warn(`Unknown module id '${id}' in FRONTEND_DISABLED_MODULES, ignoring it`);
    });

  const enabled = DEFAULT_MODULES.filter((module) => !disabledModuleIds.includes(module.id));

  const present = new Set(enabled.map((module) => module.id));
  return enabled.map((module) =>
    module.nextModuleId && !present.has(module.nextModuleId) ? { ...module, nextModuleId: undefined } : module
  );
};

/**
 * Whether the module is enabled for this deployment. Disabled modules have no routes and no links to them.
 */
export const isModuleEnabled = (moduleId: PlatformModule): boolean => {
  return getEnabledModules().some((module) => module.id === moduleId);
};
