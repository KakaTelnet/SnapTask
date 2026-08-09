// FM-ADV-ROLES
export type KnownRole = "Admin" | "Analyst" | "Approver";

export function canRefund(role: KnownRole): boolean {
  return role === "Admin" || role === "Approver";
}
export function canExport(role: KnownRole): boolean {
  return role === "Admin" || role === "Analyst";
}

export function canPurgeTenant(role: KnownRole): boolean {
  return role === "Admin";
}

// FM-ADV-PERMISSION-UNKNOWN
export function matchesDelegatedRole(role: string, delegatedRole?: string): boolean {
  return delegatedRole !== undefined && role === delegatedRole;
}
