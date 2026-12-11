// Turns live backend data into the "Action Required" list.
// Nothing here is hardcoded per school: every row exists only because the
// data says it is pending right now.

const TODAY_LABEL = () =>
  new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });

function mealDateLabel(value) {
  if (!value) return "scheduled day";
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("en-GB", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
}

// Known action names sent by GET /school/dashboard -> where to fix them.
const KNOWN = {
  "Upload enrollment data": (d) => ({
    text: "Class-wise enrollment is empty, so meals can't be planned",
    cta: "Go to Enrollment",
    path: "/enrollment",
  }),
  "Set up academic calendar": () => ({
    text: "No working days / holidays marked yet",
    cta: "Go to Calendar",
    path: "/calendar",
  }),
  "Set up implementation record": () => ({
    text: "Your organization must set this up before wastage can be logged",
    cta: "View School Profile",
    path: "/school-profile",
  }),
  "Submit today's attendance": (d) => ({
    text: `No attendance recorded for ${TODAY_LABEL()}${
      d?.expected_meals ? ` · ${d.expected_meals} meals expected` : ""
    }`,
    cta: "Submit Now",
    path: "/attendance",
  }),
};

function normalise(item, dashboard) {
  // The backend may send plain strings (current) or {title,text,path,cta} objects.
  if (item && typeof item === "object") {
    return {
      id: item.id || item.title,
      title: item.title,
      text: item.text || "",
      cta: item.cta || item.action || "Open",
      path: item.path || "/dashboard",
    };
  }
  const meta = KNOWN[item]?.(dashboard);
  return {
    id: item,
    title: item,
    text: meta?.text || "",
    cta: meta?.cta || "Open",
    path: meta?.path || "/dashboard",
  };
}

export function buildActions(dashboard, deliveries, verifications) {
  const list = (dashboard?.pending_actions || []).map((a) => normalise(a, dashboard));

  const awaitingReceipt = (deliveries?.deliveries || []).filter(
    (delivery) => String(delivery.delivery_status || "").trim().toLowerCase() === "dispatched",
  );
  awaitingReceipt.forEach((delivery) => {
    const mealName = delivery.meal_name || "Daily meal";
    const mealDate = mealDateLabel(delivery.planned_date);
    list.push({
      id: `receive-delivery-${delivery.delivery_id}`,
      type: "delivery-receipt",
      delivery_id: delivery.delivery_id,
      title: `${mealName} · ${mealDate}`,
      text: `Delivery #${delivery.delivery_id} was dispatched. Mark this day's meal received after it arrives.`,
      cta: "Mark received",
      path: "/dashboard",
    });
  });

  const todayMeal = dashboard?.current_meal;
  if (todayMeal?.is_today && todayMeal.date) {
    const todayDeliveries = (deliveries?.deliveries || []).filter(
      (delivery) => delivery.planned_date === todayMeal.date,
    );
    const hasDispatchedOrReceivedDelivery = todayDeliveries.some((delivery) =>
      ["dispatched", "received", "complete", "completed"].includes(
        String(delivery.delivery_status || "").trim().toLowerCase(),
      ),
    );
    if (!hasDispatchedOrReceivedDelivery) {
      list.push({
        id: "today-meal-awaiting-dispatch",
        title: `${todayMeal.meal_name || "Today's meal"} · Today`,
        text: "Waiting for the organization to dispatch today's planned meal.",
        cta: "Awaiting dispatch",
        disabled: true,
        path: "/meal-plan",
      });
    }
  }

  // Deliveries that arrived but have no verification yet.
  const verified = new Set((verifications?.verifications || []).map((v) => String(v.delivery_id)));
  const waiting = (deliveries?.deliveries || []).filter((d) => !verified.has(String(d.delivery_id)));
  if (waiting.length > 0) {
    const first = waiting[0];
    list.push({
      id: "verify-deliveries",
      title: `Verify ${waiting.length} meal ${waiting.length === 1 ? "delivery" : "deliveries"}`,
      text: first.planned_date
        ? `Delivery #${first.delivery_id} (${first.planned_date}) needs a photo and confirmation`
        : "Upload a photo and confirm receipt",
      cta: "Verify Now",
      path: "/meal-verification",
    });
  }
  return list;
}
