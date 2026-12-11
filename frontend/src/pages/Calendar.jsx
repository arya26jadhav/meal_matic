import React, { useEffect, useMemo, useState } from "react";
import {
  Leaf,
  Bell,
  UserCircle,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Plus,
  CalendarCheck,
  Info,
  X,
  School,
  CalendarDays,
  Trash2,
  Utensils,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { getCalendar, saveCalendar, getUserId } from "../services/apiService";

import "./Calendar.css";

// The backend only knows WORKING / HOLIDAY per date. "Holiday" and
// "Special Holiday" both mean the school is closed that day, so both
// map to HOLIDAY; a plain "School Event" doesn't close the school, so
// it maps to WORKING (meal is still served, the day is just noted).
function toDayType(type) {
  return type === "event" ? "WORKING" : "HOLIDAY";
}

function fromDayType(dayType) {
  return dayType === "WORKING"
    ? { type: "event", title: "School Event" }
    : { type: "holiday", title: "Holiday" };
}

const monthNames = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

const weekDays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function Calendar() {
  const today = new Date();

  const [currentMonth, setCurrentMonth] = useState(8);
  const [currentYear, setCurrentYear] = useState(2026);

  const [view, setView] = useState("Month");

  const [events, setEvents] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [saving, setSaving] = useState(false);

  const [form, setForm] = useState({
    date: "",
    type: "",
    remarks: "",
  });

  const userId = getUserId();

  useEffect(() => {
    if (!userId) {
      setLoadError("No logged-in user found.");
      return;
    }
    getCalendar(userId)
      .then((data) => {
        setEvents(
          (data.calendar || []).map((r) => ({
            id: r.calendar_id,
            date: typeof r.date === "string" ? r.date : String(r.date),
            ...fromDayType(r.day_type),
          }))
        );
      })
      .catch((err) => setLoadError(err.message));
  }, [userId]);

  const persist = async (nextEvents) => {
    if (!userId) return;
    setSaving(true);
    try {
      await saveCalendar(
        userId,
        nextEvents.map((ev) => ({
          date: ev.date,
          day_type: toDayType(ev.type),
        }))
      );
    } catch (err) {
      alert(err.message || "Failed to save calendar.");
    } finally {
      setSaving(false);
    }
  };

  // --------------------------------------------------
  // Generate calendar days
  // --------------------------------------------------

  const calendarDays = useMemo(() => {
    const firstDay = new Date(currentYear, currentMonth, 1);

    // JS: Sunday = 0, Monday = 1
    let startingDay = firstDay.getDay();

    // Convert to Monday = 0
    startingDay = startingDay === 0 ? 6 : startingDay - 1;

    const daysInMonth = new Date(
      currentYear,
      currentMonth + 1,
      0
    ).getDate();

    const daysInPreviousMonth = new Date(
      currentYear,
      currentMonth,
      0
    ).getDate();

    const result = [];

    // Previous month
    for (let i = startingDay - 1; i >= 0; i--) {
      result.push({
        day: daysInPreviousMonth - i,
        currentMonth: false,
      });
    }

    // Current month
    for (let day = 1; day <= daysInMonth; day++) {
      result.push({
        day,
        currentMonth: true,
      });
    }

    // Next month
    let nextDay = 1;

    while (result.length < 42) {
      result.push({
        day: nextDay,
        currentMonth: false,
      });

      nextDay++;
    }

    return result;
  }, [currentMonth, currentYear]);

  // --------------------------------------------------
  // Date helper
  // --------------------------------------------------

  const formatDate = (day) => {
    const month = String(currentMonth + 1).padStart(2, "0");
    const date = String(day).padStart(2, "0");

    return `${currentYear}-${month}-${date}`;
  };

  // --------------------------------------------------
  // Previous month
  // --------------------------------------------------

  const previousMonth = () => {
    if (currentMonth === 0) {
      setCurrentMonth(11);
      setCurrentYear((prev) => prev - 1);
    } else {
      setCurrentMonth((prev) => prev - 1);
    }
  };

  // --------------------------------------------------
  // Next month
  // --------------------------------------------------

  const nextMonth = () => {
    if (currentMonth === 11) {
      setCurrentMonth(0);
      setCurrentYear((prev) => prev + 1);
    } else {
      setCurrentMonth((prev) => prev + 1);
    }
  };

  // --------------------------------------------------
  // Event lookup
  // --------------------------------------------------

  const getEventForDate = (date) => {
    return events.find((event) => event.date === date);
  };

  // --------------------------------------------------
  // Add event
  // --------------------------------------------------

  const handleAddEvent = (e) => {
    e.preventDefault();

    if (!form.date || !form.type) {
      alert("Please select a date and event type.");
      return;
    }

    const newEvent = {
      id: Date.now(),
      date: form.date,
      type: form.type,
      title:
        form.type === "holiday"
          ? "Holiday"
          : form.type === "special"
          ? "Special Holiday"
          : "School Event",
      remarks: form.remarks,
    };

    const nextEvents = [
      ...events.filter((ev) => ev.date !== newEvent.date),
      newEvent,
    ];

    setEvents(nextEvents);
    persist(nextEvents);

    setForm({
      date: "",
      type: "",
      remarks: "",
    });
  };

  // --------------------------------------------------
  // Remove event
  // --------------------------------------------------

  const removeEvent = (id) => {
    const nextEvents = events.filter((event) => event.id !== id);
    setEvents(nextEvents);
    persist(nextEvents);
  };

  // --------------------------------------------------
  // Statistics
  // --------------------------------------------------

  const daysInCurrentMonth = new Date(
    currentYear,
    currentMonth + 1,
    0
  ).getDate();

  const currentMonthEvents = events.filter((event) =>
    event.date.startsWith(
      `${currentYear}-${String(currentMonth + 1).padStart(2, "0")}`
    )
  );

  const holidayCount = currentMonthEvents.filter(
    (event) => event.type === "holiday"
  ).length;

  // Weekends
  let weekendCount = 0;

  for (let day = 1; day <= daysInCurrentMonth; day++) {
    const date = new Date(currentYear, currentMonth, day);

    if (date.getDay() === 0 || date.getDay() === 6) {
      weekendCount++;
    }
  }

  const workingDays = daysInCurrentMonth - weekendCount;

  const mealServiceDays = workingDays - holidayCount;

  return (
    <div className="calendar-page">

      {/* =================================================
          SIDEBAR
      ================================================= */}

      <AppSidebar />

      {/* =================================================
          MAIN CONTENT
      ================================================= */}

      <main className="calendar-main school-main">

        {/* HEADER */}

        <SchoolTopbar />

        {/* CONTENT */}

        <section className="calendar-content school-content">

          {/* PAGE HEADING */}

          <div className="calendar-page-heading">

            <div className="calendar-heading-icon">
              <CalendarDays size={27} />
            </div>

            <div>
              <h1>Calendar</h1>

              <p>
                View and manage your school's academic calendar.
                The system marks working days,
                meal-service days and important holidays automatically.
              </p>
            </div>

            <div className="calendar-year-selector">

              <CalendarDays size={17} />

              <div>
                <small>Academic Year</small>
                <strong>2026 - 27</strong>
              </div>

              <ChevronDown size={16} />

            </div>

          </div>

          {/* MAIN GRID */}

          <div className="calendar-layout">

            {/* ================= CALENDAR ================= */}

            <div className="calendar-left">

              <div className="calendar-box">

                {/* Calendar toolbar */}

                <div className="calendar-toolbar">

                  <div className="month-navigation">

                    <button onClick={previousMonth}>
                      <ChevronLeft size={18} />
                    </button>

                    <button onClick={nextMonth}>
                      <ChevronRight size={18} />
                    </button>

                    <h2>
                      {monthNames[currentMonth]} {currentYear}
                    </h2>

                  </div>

                  <div className="calendar-view-switch">

                    {["Month", "Week", "List"].map((item) => (
                      <button
                        key={item}
                        className={
                          view === item ? "selected" : ""
                        }
                        onClick={() => setView(item)}
                      >
                        {item}
                      </button>
                    ))}

                  </div>

                </div>

                {view === "Month" && (

                  <>
                    {/* WEEK DAYS */}

                    <div className="calendar-weekdays">

                      {weekDays.map((day) => (
                        <div key={day}>{day}</div>
                      ))}

                    </div>

                    {/* DAYS */}

                    <div className="calendar-grid">

                      {calendarDays.map((item, index) => {

                        if (!item.currentMonth) {
                          return (
                            <div
                              key={index}
                              className="calendar-day outside"
                            >
                              <span>{item.day}</span>
                            </div>
                          );
                        }

                        const date = formatDate(item.day);
                        const event = getEventForDate(date);

                        const dayDate = new Date(
                          currentYear,
                          currentMonth,
                          item.day
                        );

                        const dayOfWeek = dayDate.getDay();

                        const isWeekend =
                          dayOfWeek === 0 ||
                          dayOfWeek === 6;

                        return (
                          <div
                            key={index}
                            className={`calendar-day ${
                              isWeekend ? "weekend" : ""
                            }`}
                          >

                            <span className="day-number">
                              {item.day}
                            </span>

                            {event ? (

                              <div
                                className={`day-event ${event.type}`}
                              >
                                <span className="event-dot"></span>

                                <span>
                                  {event.title}
                                </span>
                              </div>

                            ) : isWeekend ? (

                              <div className="day-event holiday">
                                <span className="event-dot"></span>
                                <span>Holiday</span>
                                <small>(Weekend)</small>
                              </div>

                            ) : (

                              <div className="day-event meal">
                                <span className="event-dot"></span>
                                <span>Meal Day</span>
                              </div>

                            )}

                          </div>
                        );
                      })}

                    </div>

                    {/* SYSTEM INFO */}

                    <div className="calendar-info-box">

                      <div className="calendar-info-left">

                        <div className="bulb-icon">
                          💡
                        </div>

                        <div>

                          <strong>
                            The system automatically determines:
                          </strong>

                          <div className="automatic-flow">

                            <span>
                              <CalendarCheck size={14} />
                              Working Day
                            </span>

                            <b>→</b>

                            <span>
                              <Utensils size={14} />
                              Meal Service Day
                            </span>

                            <b>→</b>

                            <strong className="yes-no">
                              YES / NO
                            </strong>

                          </div>

                        </div>

                      </div>

                      <div className="calendar-info-right">

                        <Info size={17} />

                        <span>
                          You can also add school-specific
                          holidays and events manually.
                        </span>

                      </div>

                    </div>

                  </>
                )}

                {/* ================= WEEK VIEW ================= */}

                {view === "Week" && (

                  <div className="week-view">

                    <div className="week-title">
                      Week View
                    </div>

                    <div className="week-message">
                      Select a date range to view the weekly
                      academic schedule.
                    </div>

                  </div>

                )}

                {/* ================= LIST VIEW ================= */}

                {view === "List" && (

                  <div className="event-list-view">

                    {currentMonthEvents.length === 0 ? (

                      <div className="empty-events">
                        No events added for this month.
                      </div>

                    ) : (

                      currentMonthEvents.map((event) => (

                        <div
                          className="event-list-item"
                          key={event.id}
                        >

                          <div className="event-list-date">
                            {event.date}
                          </div>

                          <div className={`list-dot ${event.type}`}>
                          </div>

                          <div className="event-list-title">
                            <strong>{event.title}</strong>

                            {event.remarks && (
                              <span>
                                {event.remarks}
                              </span>
                            )}
                          </div>

                          <button
                            onClick={() =>
                              removeEvent(event.id)
                            }
                          >
                            <Trash2 size={15} />
                          </button>

                        </div>

                      ))

                    )}

                  </div>

                )}

              </div>

            </div>

            {/* =================================================
                RIGHT SIDEBAR
            ================================================= */}

            <aside className="calendar-right">

              {/* LEGEND */}

              <div className="side-card">

                <h3>Day Type Legend</h3>

                <div className="legend-item">
                  <span className="legend-dot meal"></span>

                  <div>
                    <strong>Meal Service Day</strong>
                    <small>
                      (Working day + meal provided)
                    </small>
                  </div>
                </div>

                <div className="legend-item">
                  <span className="legend-dot working"></span>

                  <div>
                    <strong>Working Day</strong>
                    <small>
                      (School is open, meal not served)
                    </small>
                  </div>
                </div>

                <div className="legend-item">
                  <span className="legend-dot holiday"></span>

                  <div>
                    <strong>Holiday</strong>
                    <small>
                      (School closed)
                    </small>
                  </div>
                </div>

                <div className="legend-item">
                  <span className="legend-dot special"></span>

                  <div>
                    <strong>Special Holiday</strong>
                    <small>
                      (e.g. Teacher's Day, National Holiday)
                    </small>
                  </div>
                </div>

              </div>

              {/* MONTHLY SUMMARY */}

              <div className="side-card">

                <div className="side-card-heading">
                  <h3>Monthly Summary</h3>
                  <Leaf size={19} />
                </div>

                <div className="summary-row">

                  <CalendarCheck size={17} />

                  <span>Total Working Days</span>

                  <strong>{workingDays}</strong>

                </div>

                <div className="summary-row">

                  <Utensils size={17} />

                  <span>Meal Service Days</span>

                  <strong>{mealServiceDays}</strong>

                </div>

                <div className="summary-row">

                  <span className="summary-holiday-icon">
                    ▣
                  </span>

                  <span>Holidays</span>

                  <strong>{holidayCount}</strong>

                </div>

              </div>

              {/* ADD EVENT */}

              <div className="side-card add-event-card">

                <div className="side-card-heading">

                  <h3>Add Holiday / Event</h3>

                  <Plus size={15} />

                </div>

                <form onSubmit={handleAddEvent}>

                  <label>Date</label>

                  <div className="input-with-icon">

                    <input
                      type="date"
                      value={form.date}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          date: e.target.value,
                        })
                      }
                    />

                    <CalendarDays size={14} />

                  </div>

                  <label>Event Type</label>

                  <select
                    value={form.type}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        type: e.target.value,
                      })
                    }
                  >

                    <option value="">
                      Select type
                    </option>

                    <option value="holiday">
                      Holiday
                    </option>

                    <option value="special">
                      Special Holiday
                    </option>

                    <option value="event">
                      School Event
                    </option>

                  </select>

                  <label>Remarks (optional)</label>

                  <textarea
                    placeholder="e.g. Annual Day, Exam, etc."
                    value={form.remarks}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        remarks: e.target.value,
                      })
                    }
                  />

                  <button
                    className="add-event-button"
                    type="submit"
                    disabled={saving}
                  >
                    {saving ? "Saving…" : "Add Event"}
                  </button>

                  {loadError && (
                    <p style={{ color: "#c0392b", fontSize: 12, marginTop: 8 }}>
                      {loadError}
                    </p>
                  )}

                </form>

              </div>

            </aside>

          </div>

        </section>

      </main>

    </div>
  );
}

export default Calendar;