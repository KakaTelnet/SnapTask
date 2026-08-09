// FM-MONO-AUTH
export function requirePermission(userId: string, permission: "subscription:cancel"): void {
  if (!userId || permission !== "subscription:cancel") throw new Error("forbidden");
}
