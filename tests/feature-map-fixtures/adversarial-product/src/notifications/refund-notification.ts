type Refunded = { type: "order.refunded"; orderId: string; notifyBySms: boolean };

function sendEmail(orderId: string): string {
  return `email:${orderId}`;
}
// FM-ADV-NOTIFY-PARTIAL
export function onOrderRefunded(event: Refunded): string[] {
  const deliveries = [sendEmail(event.orderId)];
  if (event.notifyBySms) deliveries.push("sms-handler-not-registered");
  return deliveries;
}
