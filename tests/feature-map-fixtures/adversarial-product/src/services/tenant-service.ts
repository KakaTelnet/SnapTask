import { canPurgeTenant, KnownRole } from "../policies/permissions";

// FM-ADV-PURGE
export function purgeTenant(tenantId: string, role: KnownRole): "purged" {
  if (!canPurgeTenant(role)) throw new Error("forbidden");
  void tenantId;
  return "purged";
}
