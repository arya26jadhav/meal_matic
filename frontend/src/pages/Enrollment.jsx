import React, { useEffect, useState } from "react";
import {
  Leaf,
  Plus,
  ChevronDown,
  Bell,
  UserCircle,
  Info,
  ArrowRight,
  School,
  Users,
  CalendarDays,
  Trash2,
  ClipboardList,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import {
  getEnrollment,
  saveEnrollment as saveEnrollmentApi,
  getUserId,
} from "../services/apiService";

import "./Enrollment.css";

const DEFAULT_ACADEMIC_YEAR = "2026 - 27";

function Enrollment() {
  const [classes, setClasses] = useState([]);
  const [academicYear, setAcademicYear] = useState(DEFAULT_ACADEMIC_YEAR);
  const [saved, setSaved] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [saving, setSaving] = useState(false);

  const userId = getUserId();

  useEffect(() => {
    if (!userId) {
      setLoading(false);
      setLoadError("No logged-in user found.");
      return;
    }
    getEnrollment(userId)
      .then((data) => {
        const rows = data.enrollment || [];
        if (rows.length > 0) {
          setAcademicYear(rows[0].academic_year || DEFAULT_ACADEMIC_YEAR);
        }
        setClasses(
          rows.map((r) => ({
            id: r.enrollment_id,
            className: r.class_grade,
            ageGroup: r.age_group || "",
            boys: r.boys_count ?? "",
            girls: r.girls_count ?? "",
          }))
        );
      })
      .catch((err) => setLoadError(err.message))
      .finally(() => setLoading(false));
  }, [userId]);

  // Calculate total students
  const totalStudents = classes.reduce((total, item) => {
    const boys = Number(item.boys) || 0;
    const girls = Number(item.girls) || 0;

    return total + boys + girls;
  }, 0);

  // Update field
  const updateClass = (id, field, value) => {
    setClasses((prev) =>
      prev.map((item) =>
        item.id === id
          ? {
              ...item,
              [field]:
                field === "boys" || field === "girls"
                  ? value.replace(/\D/g, "")
                  : value,
            }
          : item
      )
    );

    setSaved(false);
  };

  // Add class
  const addClass = () => {
    const nextClassNumber =
      classes.length > 0
        ? Math.max(...classes.map((item) => Number(item.className) || 0)) + 1
        : 1;

    setClasses((prev) => [
      ...prev,
      {
        id: Date.now(),
        className: String(nextClassNumber),
        ageGroup: "",
        boys: "",
        girls: "",
      },
    ]);
  };

  // Delete class
  const deleteClass = (id) => {
    setClasses((prev) => prev.filter((item) => item.id !== id));
    setSaved(false);
  };

  // Reset
  const resetForm = () => {
    setClasses([]);
    setSaved(false);
  };

  // Save
  const saveEnrollment = async () => {
    if (!userId) {
      alert("No logged-in user found.");
      return;
    }

    if (classes.length === 0) {
      alert("Add at least one class before saving.");
      return;
    }

    setSaving(true);
    try {
      await saveEnrollmentApi(
        userId,
        classes.map((item) => ({
          academic_year: academicYear,
          class_grade: item.className,
          age_group: item.ageGroup || null,
          boys_count: Number(item.boys) || 0,
          girls_count: Number(item.girls) || 0,
        }))
      );

      setSaved(true);
      setTimeout(() => setSaved(false), 3000);
    } catch (err) {
      alert(err.message || "Failed to save enrollment.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="enrollment-page">
      {/* ================= SIDEBAR ================= */}
      <AppSidebar />

      {/* ================= MAIN ================= */}
      <main className="main-content school-main">
        {/* HEADER */}
        <SchoolTopbar />

        {/* CONTENT */}
        <section className="content-area school-content">
          {/* Page heading */}
          <div className="page-heading">
            <div className="heading-icon">
              <Users size={27} />
            </div>

            <div>
              <h1>Enrollment</h1>
              <p>
                Add your class-wise student enrollment for the academic year.
              </p>
            </div>

            <div className="year-selector">
              <CalendarDays size={18} />

              <div>
                <small>Academic Year</small>
                <strong>{academicYear}</strong>
              </div>

              <ChevronDown size={17} />
            </div>
          </div>

          {/* ================= TOTAL CARD ================= */}
          <div className="total-card">
            <div className="total-card-left">
              <div className="total-icon">
                <Users size={29} />
              </div>

              <div>
                <div className="total-label">
                  Total Students
                  <span>(Auto-calculated)</span>
                </div>

                <div className="total-number">{totalStudents}</div>
              </div>
            </div>

            <div className="total-divider"></div>

            <div className="calculation-info">
              <Info size={19} />

              <p>
                Total will be calculated as
                <br />
                <strong>Boys + Girls</strong> for each class.
              </p>
            </div>

            <div className="card-decoration">
              <Leaf size={60} />
            </div>
          </div>

          {/* ================= TABLE CARD ================= */}
          <div className="enrollment-card">
            {/* Table heading */}
            <div className="table-header">
              <div className="table-title">
                <div className="table-icon">
                  <ClipboardList size={21} />
                </div>

                <h2>Class-wise Enrollment</h2>
              </div>

              <button className="add-class-btn" onClick={addClass}>
                <Plus size={17} />
                Add Class
              </button>
            </div>

            {/* TABLE */}
            <div className="table-wrapper">
              {loading && <p style={{ padding: 16 }}>Loading…</p>}
              {loadError && <p style={{ padding: 16, color: "#c0392b" }}>{loadError}</p>}
              {!loading && !loadError && classes.length === 0 && (
                <p style={{ padding: 16 }}>No classes added yet. Click "Add Class" to get started.</p>
              )}
              <table className="enrollment-table">
                <thead>
                  <tr>
                    <th>Class</th>
                    <th>Age Group (Years)</th>
                    <th>Boys</th>
                    <th>Girls</th>
                    <th>Total</th>
                    <th></th>
                  </tr>
                </thead>

                <tbody>
                  {classes.map((item) => {
                    const classTotal =
                      (Number(item.boys) || 0) +
                      (Number(item.girls) || 0);

                    return (
                      <tr key={item.id}>
                        {/* Class */}
                        <td>
                          <input
                            className="table-input class-input"
                            value={item.className}
                            onChange={(e) =>
                              updateClass(
                                item.id,
                                "className",
                                e.target.value
                              )
                            }
                          />
                        </td>

                        {/* Age */}
                        <td>
                          <input
                            className="table-input age-input"
                            placeholder="e.g. 10 - 11"
                            value={item.ageGroup}
                            onChange={(e) =>
                              updateClass(
                                item.id,
                                "ageGroup",
                                e.target.value
                              )
                            }
                          />
                        </td>

                        {/* Boys */}
                        <td>
                          <input
                            type="text"
                            inputMode="numeric"
                            className="table-input"
                            value={item.boys}
                            onChange={(e) =>
                              updateClass(
                                item.id,
                                "boys",
                                e.target.value
                              )
                            }
                          />
                        </td>

                        {/* Girls */}
                        <td>
                          <input
                            type="text"
                            inputMode="numeric"
                            className="table-input"
                            value={item.girls}
                            onChange={(e) =>
                              updateClass(
                                item.id,
                                "girls",
                                e.target.value
                              )
                            }
                          />
                        </td>

                        {/* Total */}
                        <td>
                          <div className="row-total">{classTotal}</div>
                        </td>

                        {/* Delete */}
                        <td className="delete-cell">
                          <button
                            className="delete-btn"
                            onClick={() => deleteClass(item.id)}
                            title="Delete class"
                          >
                            <Trash2 size={16} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* ================= BOTTOM ================= */}
            <div className="table-footer">
              <div className="footer-total">
                <div className="footer-total-icon">
                  <Users size={23} />
                </div>

                <div>
                  <span>Total Students</span>
                  <strong>{totalStudents}</strong>
                </div>
              </div>

              <div className="footer-actions">
                <button className="reset-btn" onClick={resetForm}>
                  Reset
                </button>

                <button
                  className={`save-btn ${saved ? "saved" : ""}`}
                  onClick={saveEnrollment}
                  disabled={saving}
                >
                  {saved ? "Saved!" : saving ? "Saving…" : "Save Enrollment"}

                  {!saved && !saving && <ArrowRight size={18} />}
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}

export default Enrollment;