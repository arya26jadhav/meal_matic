import { useCallback, useEffect, useRef, useState } from "react";
import { CalendarDays, CheckCircle2, RefreshCw, Truck } from "lucide-react";
import OrganizationLayout from "../components/organization/OrganizationLayout";
import {
  dispatchPlannedSchoolMeal,
  getOrganizationMealDeliveries,
  resolveOrganizationId,
} from "../services/organizationApi";
import "./Deliveries.css";

const DISPATCH_TABS = ["Pending", "Dispatched", "All"];
const DISPATCH_PAGE_SIZE = 10;

function deliveryStatus(delivery) {
  return String(delivery.delivery_status || "planned").toLowerCase();
}

function isPending(delivery) {
  return ["planned", "pending"].includes(deliveryStatus(delivery));
}

function isDispatched(delivery) {
  return deliveryStatus(delivery) === "dispatched";
}

function isReceived(delivery) {
  return ["received", "complete", "completed"].includes(deliveryStatus(delivery));
}

function displayStatus(delivery) {
  const status = deliveryStatus(delivery);
  return status === "planned" ? "pending" : status;
}

function statusClass(delivery) {
  const status = deliveryStatus(delivery);
  if (isReceived(delivery)) return "received";
  if (status === "dispatched") return "dispatched";
  if (status === "delayed") return "delayed";
  return "pending";
}

function deliveryDate(delivery) {
  const value =
    delivery.planned_date || delivery.dispatch_date || delivery.received_date;
  if (!value) return "No date";

  const date = new Date(`${value}T12:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
      });
}

function groupBySchool(deliveries) {
  const groups = new Map();
  deliveries.forEach((delivery) => {
    const key = delivery.school_id ?? `implementation-${delivery.implementation_id ?? "unassigned"}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(delivery);
  });
  return groups;
}

export default function Deliveries() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [updatingDeliveryId, setUpdatingDeliveryId] = useState(null);
  const [dispatchTab, setDispatchTab] = useState("Pending");
  const [dispatchPage, setDispatchPage] = useState(1);
  const dispatchTabRefs = useRef([]);

  const load = useCallback(async () => {
    setError("");
    try {
      const organizationId = await resolveOrganizationId();
      const deliveries = await getOrganizationMealDeliveries(organizationId);
      setRows(deliveries);
    } catch (loadError) {
      setError(loadError.message || "Could not load organization deliveries.");
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 60_000);
    window.addEventListener("focus", load);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", load);
    };
  }, [load]);

  const dispatch = async (delivery) => {
    setError("");
    const key = delivery.delivery_id ?? `${delivery.school_id}-${delivery.planned_date}`;
    setUpdatingDeliveryId(key);
    try {
      const organizationId = await resolveOrganizationId();
      await dispatchPlannedSchoolMeal(
        organizationId,
        delivery.school_id,
        delivery.planned_date,
      );
      await load();
    } catch (dispatchError) {
      setError(dispatchError.message || "Could not dispatch delivery.");
    } finally {
      setUpdatingDeliveryId(null);
    }
  };

  const activeDeliveries = rows.filter(
    (delivery) =>
      !isReceived(delivery) && deliveryStatus(delivery) !== "cancelled",
  );
  const pendingDeliveries = activeDeliveries.filter(isPending);
  const dispatchedDeliveries = activeDeliveries.filter(isDispatched);
  const dispatchTabCounts = {
    Pending: pendingDeliveries.length,
    Dispatched: dispatchedDeliveries.length,
    All: activeDeliveries.length,
  };
  const tabDeliveries = {
    Pending: pendingDeliveries,
    Dispatched: dispatchedDeliveries,
    All: activeDeliveries,
  }[dispatchTab];
  const dispatchPages = Math.max(
    1,
    Math.ceil(tabDeliveries.length / DISPATCH_PAGE_SIZE),
  );
  const currentDispatchPage = Math.min(dispatchPage, dispatchPages);
  const visibleDispatchDeliveries = tabDeliveries.slice(
    (currentDispatchPage - 1) * DISPATCH_PAGE_SIZE,
    currentDispatchPage * DISPATCH_PAGE_SIZE,
  );

  const selectDispatchTab = (tab) => {
    setDispatchTab(tab);
    setDispatchPage(1);
  };

  const handleDispatchTabKeyDown = (event, index) => {
    let nextIndex;
    if (event.key === "ArrowRight") nextIndex = (index + 1) % DISPATCH_TABS.length;
    else if (event.key === "ArrowLeft") nextIndex = (index - 1 + DISPATCH_TABS.length) % DISPATCH_TABS.length;
    else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = DISPATCH_TABS.length - 1;
    else return;

    event.preventDefault();
    selectDispatchTab(DISPATCH_TABS[nextIndex]);
    dispatchTabRefs.current[nextIndex]?.focus();
  };

  const receivedGroups = groupBySchool(rows.filter(isReceived));
  const receivedCount = rows.filter(isReceived).length;
  const delayedCount = rows.filter(
    (delivery) =>
      Number(delivery.delay_days || 0) > 0 ||
      deliveryStatus(delivery) === "delayed",
  ).length;
  const shortageCount = rows.filter(
    (delivery) => Number(delivery.shortage_quantity || 0) > 0,
  ).length;

  return (
    <OrganizationLayout title="Deliveries" subtitle="Supply Deliveries">
      <main className="deliveries-page">
        <div className="page-header">
          <div>
            <h1>Deliveries</h1>
            <p>Track delivery dates and statuses for assigned schools.</p>
          </div>
          <button className="primary-button" type="button" onClick={load}>
            <RefreshCw size={16} />
            Refresh
          </button>
        </div>

        {error && <div className="org-error">{error}</div>}

        <div className="delivery-summary">
          <div className="delivery-card">
            <span>Total</span>
            <strong>{rows.length}</strong>
          </div>
          <div className="delivery-card">
            <span>Received</span>
            <strong>{receivedCount}</strong>
          </div>
          <div className="delivery-card">
            <span>Delayed</span>
            <strong>{delayedCount}</strong>
          </div>
          <div className="delivery-card">
            <span>Shortage</span>
            <strong>{shortageCount}</strong>
          </div>
        </div>

        <div className="deliveries-card-grid">
          <section className="deliveries-panel dispatch-panel" aria-labelledby="dispatch-title">
            <header className="deliveries-panel-header">
              <span className="deliveries-panel-icon">
                <Truck size={19} />
              </span>
              <div>
                <h2 id="dispatch-title">Dispatch Meals</h2>
                <p>Dispatch meals; schools confirm receipt from their alerts.</p>
              </div>
            </header>

            <div className="dispatch-tabs" role="tablist" aria-label="Filter dispatch deliveries by status">
              {DISPATCH_TABS.map((tab, index) => (
                <button
                  key={tab}
                  ref={(element) => { dispatchTabRefs.current[index] = element; }}
                  id={`dispatch-tab-${tab.toLowerCase()}`}
                  className={dispatchTab === tab ? "active" : ""}
                  type="button"
                  role="tab"
                  aria-selected={dispatchTab === tab}
                  aria-controls="dispatch-delivery-panel"
                  tabIndex={dispatchTab === tab ? 0 : -1}
                  onClick={() => selectDispatchTab(tab)}
                  onKeyDown={(event) => handleDispatchTabKeyDown(event, index)}
                >
                  {tab} ({dispatchTabCounts[tab]})
                </button>
              ))}
            </div>

            <div
              id="dispatch-delivery-panel"
              className="dispatch-tab-panel"
              role="tabpanel"
              aria-labelledby={`dispatch-tab-${dispatchTab.toLowerCase()}`}
              tabIndex={0}
            >
              <div className="deliveries-panel-list dispatch-panel-list">
                {visibleDispatchDeliveries.map((delivery) => {
                  const dispatched = deliveryStatus(delivery) === "dispatched";
                  const rowStatus = statusClass(delivery);
                  const rowKey =
                    delivery.delivery_id ?? `${delivery.school_id}-${delivery.planned_date}`;
                  const canDispatch = Boolean(
                    delivery.implementation_id && delivery.planned_date,
                  );

                  return (
                    <article className="delivery-row" key={rowKey}>
                      <div className="delivery-row-details">
                        <strong>{delivery.school_name || `School #${delivery.school_id}`}</strong>
                        <div className="delivery-row-meta">
                          <span>
                            <CalendarDays size={14} />
                            {deliveryDate(delivery)}
                          </span>
                          <span>{delivery.meal_name || "Daily meal"}</span>
                          {delivery.delivery_id && <span>Delivery #{delivery.delivery_id}</span>}
                          <span>Shortage: {delivery.shortage_quantity ?? 0}</span>
                        </div>
                      </div>
                      <div className="delivery-row-actions">
                        <span className={`delivery-status status-${rowStatus}`}>
                          {displayStatus(delivery)}
                        </span>
                        {!dispatched && (
                          <button
                            className="delivery-action-button"
                            type="button"
                            disabled={!canDispatch || updatingDeliveryId === rowKey}
                            title={
                              !delivery.implementation_id
                                ? "The school needs an implementation record before dispatch."
                                : !delivery.planned_date
                                  ? "This delivery has no planned meal date."
                                  : undefined
                            }
                            onClick={() => dispatch(delivery)}
                          >
                            {!delivery.implementation_id
                              ? "Setup required"
                              : !delivery.planned_date
                                ? "Date required"
                                : updatingDeliveryId === rowKey
                                  ? "Dispatching…"
                                  : "Dispatch"}
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })}
                {tabDeliveries.length === 0 && (
                  <p className="delivery-empty">
                    {dispatchTab === "Pending"
                      ? "No pending deliveries."
                      : dispatchTab === "Dispatched"
                        ? "No dispatched deliveries."
                        : "No deliveries to show."}
                  </p>
                )}
              </div>
              {tabDeliveries.length > 0 && (
                <div className="dispatch-pagination" aria-label="Dispatch delivery pagination">
                  <span>
                    Showing {(currentDispatchPage - 1) * DISPATCH_PAGE_SIZE + 1}–
                    {Math.min(currentDispatchPage * DISPATCH_PAGE_SIZE, tabDeliveries.length)} of {tabDeliveries.length}
                  </span>
                  {dispatchPages > 1 && (
                    <div>
                      <button
                        type="button"
                        onClick={() => setDispatchPage(Math.max(1, currentDispatchPage - 1))}
                        disabled={currentDispatchPage === 1}
                        aria-label="Previous dispatch page"
                      >
                        Previous
                      </button>
                      <span aria-current="page">{currentDispatchPage} / {dispatchPages}</span>
                      <button
                        type="button"
                        onClick={() => setDispatchPage(Math.min(dispatchPages, currentDispatchPage + 1))}
                        disabled={currentDispatchPage === dispatchPages}
                        aria-label="Next dispatch page"
                      >
                        Next
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>

          <section
            className="deliveries-panel received-panel"
            aria-labelledby="received-title"
          >
            <header className="deliveries-panel-header">
              <span className="deliveries-panel-icon received-icon">
                <CheckCircle2 size={19} />
              </span>
              <div>
                <h2 id="received-title">Received Meals</h2>
                <p>Received meals grouped by school.</p>
              </div>
            </header>

            <div className="deliveries-panel-list">
              {Array.from(receivedGroups.entries()).map(([schoolId, deliveries]) => (
                <section className="received-school-group" key={schoolId}>
                  <h3>
                    <span className="received-group-dot" />
                    {deliveries[0].school_name || `School #${schoolId}`}
                  </h3>
                  {deliveries.map((delivery) => (
                    <article
                      className="delivery-row received-delivery-row"
                      key={delivery.delivery_id ?? `${delivery.school_id}-${delivery.planned_date}`}
                    >
                      <div className="delivery-row-details">
                        <strong>{delivery.meal_name || "Daily meal"}</strong>
                        <div className="delivery-row-meta">
                          <span>
                            <CalendarDays size={14} />
                            {deliveryDate(delivery)}
                          </span>
                          {delivery.delivery_id && <span>Delivery #{delivery.delivery_id}</span>}
                          <span>Shortage: {delivery.shortage_quantity ?? 0}</span>
                        </div>
                      </div>
                      <span className="delivery-status status-received">
                        Received
                      </span>
                    </article>
                  ))}
                </section>
              ))}
              {receivedGroups.size === 0 && (
                <p className="delivery-empty">No deliveries have been received yet.</p>
              )}
            </div>
          </section>
        </div>
      </main>
    </OrganizationLayout>
  );
}
