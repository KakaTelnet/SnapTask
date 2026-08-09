import { applyReferralCredit } from "../../../../packages/billing/src/ledger/referral-credit";

// FM-MONO-REFERRAL-MAP
export const referralHandlers = {
  "referral.qualified": applyReferralCredit
};
