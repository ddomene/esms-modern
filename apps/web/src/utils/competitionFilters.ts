import { GlobalTeamInfo } from "../api/client";

export interface CompetitionListItem {
  id: string;
  name: string;
  slug: string;
  rules_json?: Record<string, any>;
  matches_count?: number;
}

export interface CompetitionGroup<T extends CompetitionListItem = CompetitionListItem> {
  key: string;
  parentName: string;
  isGroup: boolean;
  items: Array<{ item: T; groupLabel: string }>;
}

function splitCompetitionName(comp: CompetitionListItem): {
  parentName: string;
  groupLabel: string;
  explicit: boolean;
} | null {
  const explicitParent =
    typeof comp.rules_json?.parent_competition === "string"
      ? comp.rules_json.parent_competition.trim()
      : "";
  if (explicitParent) {
    const escaped = explicitParent.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const stripped = comp.name
      .replace(new RegExp(`^${escaped}\\s*(?:-|—|:)\\s*`, "i"), "")
      .trim();
    const explicitLabel =
      typeof comp.rules_json?.group_label === "string" && comp.rules_json.group_label.trim()
        ? comp.rules_json.group_label.trim()
        : stripped || comp.name;
    return { parentName: explicitParent, groupLabel: explicitLabel, explicit: true };
  }

  for (const sep of [" - ", " — "]) {
    const idx = comp.name.lastIndexOf(sep);
    if (idx > 0) {
      const parentName = comp.name.slice(0, idx).trim();
      const groupLabel = comp.name.slice(idx + sep.length).trim();
      if (parentName && groupLabel) {
        return { parentName, groupLabel, explicit: false };
      }
    }
  }
  return null;
}

/**
 * Group multi-group competitions (e.g. "Primera Federación - Grupo 1" & "Grupo 2")
 * under a shared collapsible parent entry while preserving standalone competitions.
 */
export function groupCompetitions<T extends CompetitionListItem>(
  competitions: T[]
): CompetitionGroup<T>[] {
  const candidates = competitions.map((comp) => ({
    comp,
    split: splitCompetitionName(comp),
  }));

  const parentCounts = new Map<string, number>();
  for (const { split } of candidates) {
    if (!split) continue;
    const key = split.parentName.toLowerCase();
    parentCounts.set(key, (parentCounts.get(key) ?? 0) + 1);
  }

  const result: CompetitionGroup<T>[] = [];
  const groupByKey = new Map<string, CompetitionGroup<T>>();

  for (const { comp, split } of candidates) {
    const pKey = split ? split.parentName.toLowerCase() : "";
    const shouldGroup =
      split !== null && (split.explicit || (parentCounts.get(pKey) ?? 0) >= 2);

    if (!shouldGroup || !split) {
      result.push({
        key: comp.id,
        parentName: comp.name,
        isGroup: false,
        items: [{ item: comp, groupLabel: comp.name }],
      });
      continue;
    }

    let grp = groupByKey.get(pKey);
    if (!grp) {
      grp = {
        key: `group:${pKey}`,
        parentName: split.parentName,
        isGroup: true,
        items: [],
      };
      groupByKey.set(pKey, grp);
      result.push(grp);
    }
    grp.items.push({ item: comp, groupLabel: split.groupLabel });
  }

  for (const grp of result) {
    if (grp.isGroup && grp.items.length > 1) {
      grp.items.sort((a, b) =>
        a.groupLabel.localeCompare(b.groupLabel, "es", { numeric: true, sensitivity: "base" })
      );
    }
  }

  return result;
}

export function isCupCompetition(comp: CompetitionListItem): boolean {
  const cType = String(comp.rules_json?.competition_type || "LEAGUE").toUpperCase();
  const fmt = String(comp.rules_json?.format || "").toUpperCase();
  return (
    cType === "CUP" ||
    fmt === "KNOCKOUT_SINGLE" ||
    fmt === "KNOCKOUT_DOUBLE" ||
    fmt === "GROUPS_THEN_KNOCKOUT"
  );
}

export function teamBelongsToCompetition(
  team: GlobalTeamInfo,
  comp: CompetitionListItem
): boolean {
  if (team.league_id === comp.id) return true;
  const pids = comp.rules_json?.participant_team_ids;
  return Array.isArray(pids) && pids.includes(team.id);
}

export function countTeamsInCompetition(
  allTeams: GlobalTeamInfo[],
  comp: CompetitionListItem
): number {
  return allTeams.filter((t) => teamBelongsToCompetition(t, comp)).length;
}

export function filterGlobalTeams(
  allTeams: GlobalTeamInfo[],
  leagues: CompetitionListItem[],
  compFilter: string,
  searchFilter: string
): GlobalTeamInfo[] {
  const regularLeagues = leagues.filter((lg) => !isCupCompetition(lg));
  const q = searchFilter.trim().toLowerCase();

  return allTeams.filter((team) => {
    if (compFilter === "LEAGUES_ONLY") {
      if (!regularLeagues.some((lg) => lg.id === team.league_id)) return false;
    } else if (compFilter !== "ALL") {
      const comp = leagues.find((l) => l.id === compFilter);
      if (comp && !teamBelongsToCompetition(team, comp)) return false;
    }

    if (q) {
      const matchesAbbr = team.abbr.toLowerCase().includes(q);
      const matchesName = team.full_name.toLowerCase().includes(q);
      if (!matchesAbbr && !matchesName) return false;
    }
    return true;
  });
}
