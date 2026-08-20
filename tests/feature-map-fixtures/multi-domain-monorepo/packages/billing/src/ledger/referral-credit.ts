import { DomainEvent } from "../../../shared/src/events";

// FM-MONO-OMISSION
export function applyReferralCredit(event: DomainEvent): "credit-applied" {
  if (event.type !== "referral.qualified") throw new Error("wrong event");
  return "credit-applied";
}
