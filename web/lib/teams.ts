/** Words for teams (Phase 2 steps 4-6). */

import type { InterdisciplinaryType, TeamStatus } from "./api/types";

export const TEAM_STATUS: Record<TeamStatus, { label: string; tone: "slate" | "green" | "red" | "navy" | "sky" }> = {
  forming: { label: "Forming", tone: "sky" },
  active: { label: "Active", tone: "green" },
  withdrawn: { label: "Withdrawn", tone: "red" },
  completed: { label: "Completed", tone: "navy" },
};

export const INTERDISCIPLINARY: Record<InterdisciplinaryType, string> = {
  inter_dept_students: "Students from more than one department",
  cross_dept_cosupervisor: "Co-supervisor from another department",
  cross_dept_adoption: "Project adopted from another department",
};

export const MENTOR_KIND = { supervisor: "Supervisor", co_supervisor: "Co-supervisor" } as const;

export const CHANGE_KIND = { project: "Change of project", title: "Change of title", members: "Change of members", mentor: "Change of supervisor" } as const;

export const CHANGE_STATUS = {
  pending: { label: "Being decided", tone: "sky" },
  approved: { label: "Approved, to be applied", tone: "orange" },
  rejected: { label: "Rejected", tone: "red" },
  applied: { label: "Done", tone: "green" },
  withdrawn: { label: "Withdrawn", tone: "slate" },
} as const;

export const DECISION_WORDS: Record<string, string> = { recommend: "Recommended", approve: "Approved", reject: "Rejected" };
