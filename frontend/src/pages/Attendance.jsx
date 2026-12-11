import React, { useEffect, useRef, useState } from "react";
import { API_URL } from '../services/apiConfig';

import {
  Leaf,
  Bell,
  UserCircle,
  ChevronDown,
  Camera,
  UserCheck,
  UserX,
  Upload,
  X,
  CheckCircle,
  AlertTriangle,
  School,
  CalendarDays,
  Utensils,
  CalendarCheck,
  Loader2,
  Sparkles,
} from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import SchoolTopbar from "../components/SchoolTopbar";
import { getAttendance, submitAttendance, extractAttendanceFromPhoto, formatDate, getUserId } from "../services/apiService";

import "./Attendance.css";


// =====================================================
// CLASS GRADE OPTIONS (required by the backend per-row)
// =====================================================

const CLASS_GRADE_OPTIONS = [
  "Nursery", "LKG", "UKG",
  "1", "2", "3", "4", "5", "6", "7", "8",
];

function mapStatus(status) {
  if (status === "VERIFIED") return "Verified";
  return "Pending/Flagged";
}


function Attendance() {

  // ===================================================
  // STATES
  // ===================================================

  const [selectedImage, setSelectedImage] = useState(null);

  const [imagePreview, setImagePreview] = useState(null);

  const [presentCount, setPresentCount] = useState("");

  const [absentCount, setAbsentCount] = useState("");

  const [classGrade, setClassGrade] = useState(CLASS_GRADE_OPTIONS[3]);

  const [history, setHistory] = useState([]);
  const [historyTab, setHistoryTab] = useState("All");
  const [historyPage, setHistoryPage] = useState(1);
  const HISTORY_PAGE_SIZE = 10;

  const [dragActive, setDragActive] = useState(false);

  const [submitting, setSubmitting] = useState(false);

  const [loadError, setLoadError] = useState("");

  const [extracting, setExtracting] = useState(false);

  const [extractInfo, setExtractInfo] = useState(null);

  const fileInputRef = useRef(null);

  const userId = getUserId();


  // ===================================================
  // LOAD HISTORY FROM BACKEND
  // ===================================================

  const loadHistory = () => {
    if (!userId) {
      setLoadError("No logged-in user found.");
      return;
    }
    getAttendance(userId)
      .then((data) => {
        setHistory(
          (data.attendance || []).map((r) => ({
            id: r.attendance_id,
            date: r.date,
            present: r.present_count,
            classGrade: r.class_grade,
            image: r.register_photo
              ? `${API_URL}/${r.register_photo.replace(/\\/g, "/")}`
              : null,
            status: mapStatus(r.verification_status),
          }))
        );
      })
      .catch((err) => setLoadError(err.message));
  };

  useEffect(() => {
    loadHistory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);


  // ===================================================
  // IMAGE HANDLING
  // ===================================================

  const handleFile = (file) => {

    if (!file) return;

    // Only allow images
    if (!file.type.startsWith("image/")) {
      alert("Please upload a JPEG or PNG image.");
      return;
    }

    setSelectedImage(file);

    const previewUrl = URL.createObjectURL(file);

    setImagePreview(previewUrl);

    runExtraction(file);
  };


  // Reads present/absent counts from the register photo and auto-fills the
  // fields. Teacher can still edit before submitting.
  const runExtraction = async (file = selectedImage) => {

    if (!file || !userId) return;

    setExtracting(true);

    setExtractInfo(null);

    try {

      const result = await extractAttendanceFromPhoto(userId, {
        date: formatDate(),
        classGrade,
        photo: file,
      });

      if (result.readable) {
        setPresentCount(String(result.present_count));
        if (result.absent_count !== null && result.absent_count !== undefined) {
          setAbsentCount(String(result.absent_count));
        }
      }

      setExtractInfo({ ok: result.readable, ...result });

    } catch (err) {

      setExtractInfo({
        ok: false,
        notes: err.message || "Could not read the photo. Enter counts manually.",
      });

    } finally {

      setExtracting(false);
    }
  };


  const handleFileInput = (event) => {

    const file = event.target.files?.[0];

    handleFile(file);
  };


  const handleDragOver = (event) => {

    event.preventDefault();

    setDragActive(true);
  };


  const handleDragLeave = () => {

    setDragActive(false);
  };


  const handleDrop = (event) => {

    event.preventDefault();

    setDragActive(false);

    const file = event.dataTransfer.files?.[0];

    handleFile(file);
  };


  const removeImage = () => {

    if (imagePreview) {
      URL.revokeObjectURL(imagePreview);
    }

    setSelectedImage(null);

    setImagePreview(null);

    setExtractInfo(null);

    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };


  // ===================================================
  // SUBMIT ATTENDANCE
  // ===================================================

  const handleSubmit = async (event) => {

    event.preventDefault();

    if (!userId) {
      alert("No logged-in user found.");
      return;
    }

    if (!selectedImage) {
      alert("Please upload an attendance image.");
      return;
    }

    if (presentCount === "") {
      alert("Please enter the present count.");
      return;
    }

    const present = Number(presentCount);

    const absent =
      absentCount === ""
        ? 0
        : Number(absentCount);

    if (present < 0 || absent < 0) {
      alert("Attendance count cannot be negative.");
      return;
    }

    setSubmitting(true);

    try {
      await submitAttendance(userId, {
        date: formatDate(),
        classGrade,
        presentCount: present,
        photo: selectedImage,
      });

      loadHistory();

      // Reset form
      setSelectedImage(null);
      setImagePreview(null);
      setPresentCount("");
      setAbsentCount("");
      setExtractInfo(null);

      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }

      alert("Attendance submitted successfully!");
    } catch (err) {
      alert(err.message || "Failed to submit attendance.");
    } finally {
      setSubmitting(false);
    }
  };


  // ===================================================
  // NAVIGATION
  // ===================================================

  const navigate = (path) => {

    window.location.href = path;
  };


  // ===================================================
  // RENDER
  // ===================================================

  const filteredHistory = history.filter((r) =>
    historyTab === "All"
      ? true
      : historyTab === "Verified"
        ? r.status === "Verified"
        : r.status !== "Verified"
  );
  const pageCount = Math.max(1, Math.ceil(filteredHistory.length / HISTORY_PAGE_SIZE));
  const safePage = Math.min(historyPage, pageCount);
  const pageItems = filteredHistory.slice(
    (safePage - 1) * HISTORY_PAGE_SIZE,
    safePage * HISTORY_PAGE_SIZE
  );
  const changeHistoryTab = (t) => {
    setHistoryTab(t);
    setHistoryPage(1);
  };

  return (

    <div className="attendance-page">


      {/* =================================================
          SIDEBAR
      ================================================= */}

      <AppSidebar />



      {/* =================================================
          MAIN
      ================================================= */}

      <main className="attendance-main school-main">


        {/* =================================================
            HEADER
        ================================================= */}

        <SchoolTopbar />



        {/* =================================================
            CONTENT
        ================================================= */}

        <section className="attendance-content school-content">


          {/* PAGE HEADING */}

          <div className="attendance-title">

            <div className="attendance-title-icon">

              <CalendarCheck size={27} />

            </div>

            <div>

              <h1>
                Attendance
              </h1>

              <p>
                Upload daily attendance records
                and maintain attendance history.
              </p>

            </div>

          </div>



          {/* =================================================
              TWO COLUMN
          ================================================= */}

          <div className="attendance-layout">


            {/* =================================================
                LEFT: UPLOAD
            ================================================= */}

            <div className="attendance-upload-card">


              <h2>
                Upload Daily Attendance
              </h2>

              <p className="attendance-description">

                Upload an attendance register
                photo for today's attendance.

              </p>


              {/* UPLOAD AREA */}

              <div
                className={`attendance-drop-zone ${
                  dragActive
                    ? "drag-active"
                    : ""
                } ${
                  imagePreview
                    ? "has-image"
                    : ""
                }`}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                onClick={() =>
                  fileInputRef.current?.click()
                }
              >

                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png"
                  onChange={handleFileInput}
                  hidden
                />


                {imagePreview ? (

                  <div className="attendance-preview-wrapper">

                    <img
                      src={imagePreview}
                      alt="Attendance preview"
                      className="attendance-preview"
                    />

                    <button
                      type="button"
                      className="remove-image"
                      onClick={(event) => {
                        event.stopPropagation();
                        removeImage();
                      }}
                    >
                      <X size={17} />
                    </button>

                    <div className="preview-overlay">

                      <Upload size={18} />

                      <span>
                        Click to change image
                      </span>

                    </div>

                  </div>

                ) : (

                  <>

                    <div className="upload-camera-icon">

                      <Camera size={30} />

                    </div>

                    <strong>
                      Drag & drop or click to
                      upload attendance photo
                    </strong>

                    <span>
                      JPEG / PNG
                    </span>

                  </>

                )}

              </div>



              {/* AUTO-READ STATUS */}

              {imagePreview && (

                <div className={`attendance-autoread ${extracting ? "reading" : extractInfo?.ok ? "ok" : "fail"}`}>

                  {extracting ? (
                    <>
                      <Loader2 size={16} className="spin" />
                      <span>Reading register photo...</span>
                    </>
                  ) : extractInfo ? (
                    <>
                      {extractInfo.ok ? <Sparkles size={16} /> : <AlertTriangle size={16} />}
                      <span>
                        {extractInfo.ok
                          ? `Auto-filled from photo (${extractInfo.confidence} confidence). Please verify. `
                          : "Couldn't read counts automatically. "}
                        {extractInfo.notes}
                      </span>
                      <button
                        type="button"
                        className="autoread-retry"
                        onClick={() => runExtraction()}
                      >
                        Read again
                      </button>
                    </>
                  ) : null}

                </div>

              )}


              {/* COUNT INPUTS */}

              <div className="attendance-counts">


                {/* CLASS GRADE */}

                <div className="attendance-input-group">

                  <label>
                    Class / Grade
                  </label>

                  <div className="attendance-input-wrapper">

                    <select
                      value={classGrade}
                      onChange={(e) => setClassGrade(e.target.value)}
                      style={{ border: "none", outline: "none", width: "100%", background: "transparent" }}
                    >
                      {CLASS_GRADE_OPTIONS.map((grade) => (
                        <option key={grade} value={grade}>
                          {grade}
                        </option>
                      ))}
                    </select>

                  </div>

                </div>


                {/* PRESENT */}

                <div className="attendance-input-group">

                  <label>
                    Total Present Count
                  </label>

                  <div className="attendance-input-wrapper">

                    <UserCheck size={17} />

                    <input
                      type="number"
                      min="0"
                      placeholder="Enter count"
                      value={presentCount}
                      onChange={(e) =>
                        setPresentCount(
                          e.target.value
                        )
                      }
                    />

                  </div>

                </div>


                {/* ABSENT */}

                <div className="attendance-input-group">

                  <label>
                    Total Absent Count
                  </label>

                  <div className="attendance-input-wrapper">

                    <UserX size={17} />

                    <input
                      type="number"
                      min="0"
                      placeholder="Enter count"
                      value={absentCount}
                      onChange={(e) =>
                        setAbsentCount(
                          e.target.value
                        )
                      }
                    />

                  </div>

                </div>

              </div>



              {/* SUBMIT */}

              <button
                className="submit-attendance"
                onClick={handleSubmit}
                disabled={submitting}
              >

                <Upload size={17} />

                {submitting ? "Submitting…" : "Submit Attendance"}

              </button>


              <div className="attendance-note">

                <InfoIcon />

                <span>
                  The uploaded image will be
                  used for attendance verification.
                </span>

              </div>


            </div>



            {/* =================================================
                RIGHT: HISTORY
            ================================================= */}

            <div className="attendance-history-card">


              <div className="history-header">

                <div>

                  <h2>
                    Past Attendance History
                  </h2>

                  <p>
                    Previous attendance submissions
                  </p>

                </div>

                <div className="history-count">

                  {filteredHistory.length}

                  <small>
                    Records
                  </small>

                </div>

              </div>



              <div className="history-tabs" role="tablist">
                {["All", "Verified", "Pending"].map((t) => (
                  <button
                    key={t}
                    type="button"
                    className={historyTab === t ? "on" : ""}
                    onClick={() => changeHistoryTab(t)}
                  >
                    {t === "Pending" ? "Pending/Flagged" : t}
                  </button>
                ))}
              </div>

              {/* TABLE HEADER */}

              <div className="history-table-header">

                <div>
                  <CalendarDays size={15} />
                  Date
                </div>

                <div>
                  <UserCheck size={15} />
                  Present Count
                </div>

                <div>
                  Photo Preview
                </div>

                <div>
                  Verification Status
                </div>

                <div>
                </div>

              </div>



              {/* HISTORY */}

              <div className="history-list">

                {loadError && (
                  <div className="empty-history">
                    <AlertTriangle size={28} />
                    <p>{loadError}</p>
                  </div>
                )}

                {!loadError && filteredHistory.length === 0 ? (

                  <div className="empty-history">

                    <CalendarCheck size={28} />

                    <p>
                      No attendance records yet.
                    </p>

                  </div>

                ) : (

                  pageItems.map((record) => (

                    <div
                      className="history-row"
                      key={record.id}
                    >


                      {/* DATE */}

                      <div className="history-date">

                        {record.date}

                      </div>


                      {/* PRESENT */}

                      <div className="history-present">

                        <UserCheck size={14} />

                        {record.present}

                      </div>


                      {/* IMAGE */}

                      <div className="history-image">

                        {record.image ? (
                          <img
                            src={record.image}
                            alt="Attendance"
                          />
                        ) : (
                          <span style={{ fontSize: 12, color: "#888" }}>No photo</span>
                        )}

                      </div>


                      {/* STATUS */}

                      <div>

                        {record.status ===
                        "Verified" ? (

                          <div className="verified-status">

                            <CheckCircle
                              size={15}
                            />

                            Verified

                          </div>

                        ) : (

                          <div className="pending-status">

                            <AlertTriangle
                              size={15}
                            />

                            Pending/Flagged

                          </div>

                        )}

                      </div>


                      <div style={{ fontSize: 12, color: "#888" }}>
                        Class {record.classGrade}
                      </div>

                    </div>

                  ))

                )}

              </div>

              {filteredHistory.length > HISTORY_PAGE_SIZE && (
                <div className="history-pager">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setHistoryPage(safePage - 1)}
                  >
                    Previous
                  </button>
                  <span>Page {safePage} of {pageCount}</span>
                  <button
                    type="button"
                    disabled={safePage >= pageCount}
                    onClick={() => setHistoryPage(safePage + 1)}
                  >
                    Next
                  </button>
                </div>
              )}
            </div>

          </div>



          {/* =================================================
              FOOTER INFO
          ================================================= */}

          <div className="attendance-footer-info">

            <CalendarCheck size={16} />

            <span>
              Working Day
            </span>

            <strong>
              →
            </strong>

            <Utensils size={16} />

            <span>
              Meal Service
            </span>

            <strong>
              →
            </strong>

            <span className="footer-yes">
              Attendance Recorded
            </span>

          </div>


        </section>

      </main>

    </div>
  );
}


// =====================================================
// SMALL INFO ICON
// =====================================================

function InfoIcon() {

  return (
    <div className="attendance-info-icon">
      i
    </div>
  );
}


export default Attendance;