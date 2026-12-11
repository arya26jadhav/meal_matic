import React, { useEffect, useState } from "react";
import {
  Leaf,
  Bell,
  ChevronDown,
  Building2,
  MapPin,
  Phone,
  CheckCircle2,
  Truck,
  Trash2,
  ClipboardList,
  Clock3,
  Lightbulb,
  Send,
  TrendingUp,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { getWastage, submitWastage, formatDate, getUserId } from "../services/apiService";
import WasteForecastCard from "../components/ml/WasteForecastCard";

import "../styles/wastage.css";
import "./wastageTabs.css";

const TABS = [
  { key: "report", label: "Report Wastage", icon: ClipboardList },
  { key: "history", label: "History", icon: Clock3 },
  { key: "forecast", label: "Forecast", icon: TrendingUp },
];

const Wastage = () => {
  const [prepared, setPrepared] = useState(430);
  const [served, setServed] = useState(410);
  const [leftover, setLeftover] = useState(8.5);
  const [reason, setReason] = useState("Low Attendance");
  const [remarks, setRemarks] = useState("");
  const [history, setHistory] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [tab, setTab] = useState("report");

  const userId = getUserId();

  const wasted = Math.max(Number(prepared || 0) - Number(served || 0), 0);
  const wastageRate =
    prepared > 0 ? ((wasted / prepared) * 100).toFixed(1) : "0.0";

  const loadHistory = () => {
    if (!userId) {
      setLoadError("No logged-in user found.");
      return;
    }
    getWastage(userId)
      .then((data) => setHistory(data.wastage || []))
      .catch((err) => setLoadError(err.message));
  };

  useEffect(() => {
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!userId) {
      alert("No logged-in user found.");
      return;
    }

    setSubmitting(true);
    try {
      await submitWastage(userId, {
        date: formatDate(),
        prepared_quantity: Number(prepared),
        served_quantity: Number(served),
        leftover_quantity: Number(leftover),
        reason,
      });
      loadHistory();
      alert("Wastage report submitted successfully!");
    } catch (err) {
      alert(err.message || "This school doesn't have an implementation record yet, so wastage can't be saved.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="wastage-page">

      {/* ================= SIDEBAR ================= */}
      <AppSidebar />

      {/* ================= MAIN ================= */}
      <main className="main-content school-main">

        {/* HEADER */}
        <SchoolTopbar />

        <div className="content school-content">

          {/* ================= PAGE TITLE ================= */}
          <section className="page-heading">

            <div className="heading-icon">
              <Leaf size={30} />
            </div>

            <div>
              <h1>Food Wastage</h1>
              <p>
                Track and report leftover meals and help us reduce food waste.
              </p>
            </div>

          </section>


          {/* ================= SUMMARY + TREND ================= */}
          <section className="dashboard-grid">

            {/* SUMMARY */}
            <div className="summary-card card">

              <div className="card-heading">

                <div className="card-heading-left">
                  <ClipboardList size={21} />
                  <h3>Today's Meal Summary</h3>
                </div>

                <span className="date">
                  Mon, 18 Sep 2026
                </span>

              </div>

              <div className="summary-items">

                {/* PREPARED */}
                <div className="summary-item prepared">

                  <div className="summary-icon">
                    🍲
                  </div>

                  <div>
                    <span>Meals Prepared</span>
                    <strong>{prepared}</strong>
                    <small>meals</small>
                  </div>

                </div>


                {/* SERVED */}
                <div className="summary-item served">

                  <div className="summary-icon">
                    🍽️
                  </div>

                  <div>
                    <span>Meals Served</span>
                    <strong>{served}</strong>
                    <small>meals</small>
                  </div>

                </div>


                {/* WASTED */}
                <div className="summary-item wasted">

                  <div className="summary-icon">
                    <Trash2 size={22} />
                  </div>

                  <div>
                    <span>Wasted</span>

                    <div className="wasted-number">
                      <strong>{wasted}</strong>

                      <strong className="percentage">
                        {wastageRate}%
                      </strong>
                    </div>

                    <small>meals</small>
                  </div>

                </div>

              </div>

            </div>


            {/* TREND */}
            <div className="trend-card card">

              <div className="card-heading">

                <div className="card-heading-left">
                  <TrendingUp size={20} />
                  <h3>Wastage Trend (Last 7 Days)</h3>
                </div>

              </div>

              <div className="trend-body">

                <div className="chart">

                  <div className="chart-y">
                    <span>8%</span>
                    <span>5%</span>
                    <span>2%</span>
                    <span>0%</span>
                  </div>

                  <div className="chart-area">

                    <div className="grid-line line1"></div>
                    <div className="grid-line line2"></div>
                    <div className="grid-line line3"></div>
                    <div className="grid-line line4"></div>

                    <svg
                      viewBox="0 0 500 150"
                      preserveAspectRatio="none"
                      className="trend-line"
                    >
                      <polyline
                        points="
                          10,80
                          85,100
                          160,110
                          235,95
                          310,65
                          385,68
                          460,70
                        "
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="3"
                      />

                      <circle cx="10" cy="80" r="5" />
                      <circle cx="85" cy="100" r="5" />
                      <circle cx="160" cy="110" r="5" />
                      <circle cx="235" cy="95" r="5" />
                      <circle cx="310" cy="65" r="5" />
                      <circle cx="385" cy="68" r="5" />
                      <circle cx="460" cy="70" r="5" />

                    </svg>

                    <div className="chart-dates">
                      <span>12 Sep</span>
                      <span>13 Sep</span>
                      <span>14 Sep</span>
                      <span>15 Sep</span>
                      <span>16 Sep</span>
                      <span>17 Sep</span>
                      <span>18 Sep</span>
                    </div>

                  </div>

                </div>

                <div className="weekly-average">
                  <span>This Week</span>
                  <strong>4.3%</strong>
                  <small>avg. wastage</small>
                </div>

              </div>

            </div>

          </section>


          {/* ================= TABS ================= */}
          <div className="wastage-tabs" role="tablist">
            {TABS.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={tab === key}
                className={tab === key ? "active" : ""}
                onClick={() => setTab(key)}
              >
                <Icon size={16} />
                {label}
              </button>
            ))}
          </div>


          {/* ================= REPORT TAB ================= */}
          {tab === "report" && (
            <section className="lower-grid">

              <div className="wastage-form-card card">

                <div className="form-heading">
                  <ClipboardList size={22} />
                  <h3>Report Today's Wastage</h3>
                </div>

                <form onSubmit={handleSubmit}>

                  {/* NUMBERS */}
                  <div className="form-row">

                    <div className="form-group">

                      <label>
                        Meals Prepared
                        <span>*</span>
                      </label>

                      <input
                        type="number"
                        min="0"
                        value={prepared}
                        onChange={(e) => setPrepared(e.target.value)}
                      />

                      <small>
                        Enter meals prepared today
                      </small>

                    </div>


                    <div className="form-group">

                      <label>
                        Meals Served
                        <span>*</span>
                      </label>

                      <input
                        type="number"
                        min="0"
                        max={prepared}
                        value={served}
                        onChange={(e) =>
                          setServed(e.target.value)
                        }
                      />

                      <small>
                        Enter number of meals served
                      </small>

                    </div>


                    <div className="form-group">

                      <label>
                        Leftover Food Quantity (kg)
                        <span>*</span>
                      </label>

                      <div className="input-with-unit">

                        <input
                          type="number"
                          min="0"
                          step="0.1"
                          value={leftover}
                          onChange={(e) =>
                            setLeftover(e.target.value)
                          }
                        />

                        <span>kg</span>

                      </div>

                      <small>
                        Estimated leftover food
                      </small>

                    </div>

                  </div>


                  {/* REASON + REMARKS */}
                  <div className="form-bottom">

                    <div className="form-group reason-group">

                      <label>
                        Main Reason for Wastage
                        <span>*</span>
                      </label>

                      <div className="reason-options">

                        {[
                          "Low Attendance",
                          "Excess Preparation",
                          "Meal Rejection",
                          "Other",
                        ].map((item) => (

                          <label
                            className="radio-option"
                            key={item}
                          >

                            <input
                              type="radio"
                              name="reason"
                              value={item}
                              checked={reason === item}
                              onChange={(e) =>
                                setReason(e.target.value)
                              }
                            />

                            <span className="custom-radio"></span>

                            {item}

                          </label>

                        ))}

                      </div>

                    </div>


                    <div className="form-group remarks-group">

                      <label>
                        Additional Remarks
                        <em>(Optional)</em>
                      </label>

                      <textarea
                        maxLength={500}
                        placeholder="Please provide any additional details..."
                        value={remarks}
                        onChange={(e) =>
                          setRemarks(e.target.value)
                        }
                      />

                      <div className="character-count">
                        {remarks.length}/500
                      </div>

                    </div>

                  </div>


                  {/* SUBMIT */}
                  <button
                    type="submit"
                    className="submit-button"
                    disabled={submitting}
                  >
                    <Send size={17} />
                    {submitting ? "Submitting…" : "Submit Wastage Report"}
                    <span>→</span>
                  </button>

                </form>

              </div>

            </section>
          )}


          {/* ================= HISTORY TAB ================= */}
          {tab === "history" && (
            <section className="lower-grid">

              <div className="right-column">

                <div className="history-card card">

                  <div className="card-heading">

                    <div className="card-heading-left">
                      <Clock3 size={20} />
                      <h3>Recent Wastage History</h3>
                    </div>

                    <button className="view-all">
                      View All
                    </button>

                  </div>


                  <div className="history-table-wrapper">

                    <table>

                      <thead>
                        <tr>
                          <th>Date</th>
                          <th>Prepared</th>
                          <th>Served</th>
                          <th>Wasted</th>
                          <th>Reason</th>
                        </tr>
                      </thead>

                      <tbody>

                        {loadError && (
                          <tr><td colSpan={5}>{loadError}</td></tr>
                        )}

                        {!loadError && history.length === 0 && (
                          <tr><td colSpan={5}>No wastage records yet.</td></tr>
                        )}

                        {history.map((row) => (
                          <tr key={row.wastage_id}>
                            <td>{row.date}</td>
                            <td>{row.prepared_quantity}</td>
                            <td>{row.served_quantity}</td>
                            <td>
                              {row.prepared_quantity != null && row.served_quantity != null
                                ? Math.max(row.prepared_quantity - row.served_quantity, 0)
                                : "—"}
                            </td>
                            <td>
                              {row.reason ? (
                                <span className="reason-badge green">{row.reason}</span>
                              ) : (
                                "—"
                              )}
                            </td>
                          </tr>
                        ))}

                      </tbody>

                    </table>

                  </div>

                </div>


                {/* ================= WHY MATTERS ================= */}
                <div className="why-card">

                  <div className="why-icon">
                    <Lightbulb size={22} />
                  </div>

                  <div>

                    <h3>Why this matters?</h3>

                    <p>
                      Your wastage data helps us predict future meal
                      needs, reduce food waste and ensure better
                      nutrition for every student.
                    </p>

                  </div>

                  <Leaf className="why-leaf" size={42} />

                </div>

              </div>

            </section>
          )}


          {/* ================= FORECAST TAB ================= */}
          {tab === "forecast" && (
            <div className="forecast-scroll">
              <WasteForecastCard />
            </div>
          )}

        </div>

      </main>

    </div>
  );
};

export default Wastage;
