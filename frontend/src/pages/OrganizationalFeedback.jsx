import React, { useEffect, useState } from "react";
import { MessageSquare, Star, Building2, MapPin, Phone, Mail, Send, HeartHandshake, Headphones, Clock3, Utensils } from "lucide-react";
import AppSidebar from "../components/AppSidebar";
import ServiceChips from "../components/ServiceChips";
import SchoolTopbar from "../components/SchoolTopbar";
import { getAllocatedOrganizationsForSchool, getUserId, submitOrganizationFeedback } from "../services/apiService";
import "../styles/organizationalFeedback.css";

export default function OrganizationalFeedback() {
  const userId = getUserId();
  const [organizations, setOrganizations] = useState([]);
  const [organization, setOrganization] = useState("");
  const [overallRating, setOverallRating] = useState(0);
  const [serviceRating, setServiceRating] = useState(0);
  const [foodRating, setFoodRating] = useState(0);
  const [timelinessRating, setTimelinessRating] = useState(0);
  const [comments, setComments] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    let live = true;
    if (!userId) { setError("Your login session was not found. Please sign in again."); setLoading(false); return; }
    getAllocatedOrganizationsForSchool(userId)
      .then(rows => { if (!live) return; setOrganizations(Array.isArray(rows) ? rows : []); if (rows?.length === 1) setOrganization(String(rows[0].organization_id)); })
      .catch(e => live && setError(e.message || "Could not load allocated organizations."))
      .finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [userId]);

  const selectedOrganization = organizations.find(o => String(o.organization_id) === String(organization));
  const reset = () => { setOverallRating(0); setServiceRating(0); setFoodRating(0); setTimelinessRating(0); setComments(""); setSuccess(""); };
  const renderStars = (rating, setRating) => <div className="org-star-rating">{[1,2,3,4,5].map(star => <button key={star} type="button" className={`org-star-button ${star <= rating ? "selected" : ""}`} onClick={() => setRating(star)} aria-label={`Give ${star} out of 5 stars`}><Star size={20} fill={star <= rating ? "currentColor" : "none"}/></button>)}</div>;

  const handleSubmit = async e => {
    e.preventDefault(); setError(""); setSuccess("");
    if (!organization) return setError("No allocated organization is available to receive feedback.");
    if (![overallRating, serviceRating, foodRating, timelinessRating].every(n => n >= 1 && n <= 5)) return setError("Please provide all four ratings.");
    setSubmitting(true);
    try {
      const result = await submitOrganizationFeedback(userId, { organization_id: Number(organization), overall_rating: overallRating, service_support_rating: serviceRating, food_delivery_rating: foodRating, timeliness_rating: timelinessRating, comments });
      setSuccess(result.message || "Feedback submitted successfully. The organization can now use it in its reports."); reset();
    } catch (e) { setError(e.message || "Feedback could not be submitted."); }
    finally { setSubmitting(false); }
  };

  return <div className="org-feedback-page"><AppSidebar/><main className="org-main school-main"><SchoolTopbar/><div className="org-content school-content">
    <section className="org-hero"><div className="org-hero-text"><div className="org-eyebrow">ORGANIZATIONAL FEEDBACK FORM</div><h1>Share Your Feedback</h1><p>Your feedback helps your allocated organization improve its services and supports performance reporting.</p></div><div className="org-hero-illustration"><div className="clipboard-top"><div className="clip-handle"/><div className="clip-stars">★★★★★</div><div className="clip-line"/><div className="clip-line"/><div className="clip-line small"/></div><div className="hero-like">♡</div><div className="hero-leaf">♧</div></div></section>
    {error && <div role="alert" className="org-feedback-message error">{error}</div>}{success && <div role="status" className="org-feedback-message success">{success}</div>}
    <section className="allotted-card"><div className="allotted-title">Allocated Organization / Partner Details</div>{loading ? <p>Loading your school’s allocated organization…</p> : selectedOrganization ? <div className="allotted-content"><div className="partner-main"><div className="partner-building"><Building2 size={30}/></div><div className="partner-info"><h2>{selectedOrganization.organization_name}</h2><p className="partner-type">{selectedOrganization.organization_type || "Allocated service partner"}</p><p className="partner-description">Organization assigned to your school by the government.</p><div><ServiceChips services={selectedOrganization.services}/></div></div></div><div className="partner-divider"/><div className="partner-contact">{selectedOrganization.address && <div className="contact-row"><MapPin size={17}/><div><span>Address</span><strong>{selectedOrganization.address}</strong></div></div>}{selectedOrganization.contact && <div className="contact-row"><Phone size={17}/><div><span>Contact Number</span><strong>{selectedOrganization.contact}</strong></div></div>}{selectedOrganization.email && <div className="contact-row"><Mail size={17}/><div><span>Email</span><strong>{selectedOrganization.email}</strong></div></div>}</div><div className="partner-status"><span/>Active Partner</div></div> : <p>{organizations.length === 0 ? "No active organization is currently allocated to your school. Contact the government administrator if this is incorrect." : "Select an allocated organization below."}</p>}</section>
    <form className="org-form-card" onSubmit={handleSubmit}><div className="organization-section"><label className="form-label"><HeartHandshake size={17}/><span>Allocated Organization / Partner <b>*</b></span></label><div className="org-select-wrapper"><select value={organization} onChange={e => setOrganization(e.target.value)} disabled={loading || organizations.length === 0}><option value="">{loading ? "Loading…" : "Choose an allocated organization"}</option>{organizations.map(org => <option key={org.organization_id} value={org.organization_id}>{org.organization_name}{org.services?.length ? ` — ${org.services.map(x => x.label).join(", ")}` : ""}</option>)}</select></div><small>Only organizations currently allocated to your school are listed.</small></div>
    <div className="ratings-container"><div className="org-rating-item"><div className="rating-label"><Star size={18}/><span>Overall Rating <b>*</b></span></div>{renderStars(overallRating,setOverallRating)}<small>(1–5 stars)</small></div><div className="rating-divider"/><div className="org-rating-item"><div className="rating-label"><Headphones size={18}/><span>Service / Support Rating <b>*</b></span></div>{renderStars(serviceRating,setServiceRating)}<small>(1–5 stars)</small></div><div className="rating-divider"/><div className="org-rating-item"><div className="rating-label"><Utensils size={18}/><span>Food Supply / Delivery Rating <b>*</b></span></div>{renderStars(foodRating,setFoodRating)}<small>(1–5 stars)</small></div><div className="rating-divider"/><div className="org-rating-item"><div className="rating-label"><Clock3 size={18}/><span>Timeliness Rating <b>*</b></span></div>{renderStars(timelinessRating,setTimelinessRating)}<small>(1–5 stars)</small></div></div>
    <div className="comments-section"><label className="comments-label"><MessageSquare size={17}/><span>Comments / Suggestions <em>(Optional)</em></span></label><textarea value={comments} onChange={e => setComments(e.target.value)} maxLength={500} placeholder="Share your thoughts, suggestions or any other feedback…"/><div className="character-count">{comments.length}/500</div></div><div className="form-actions"><button type="submit" className="submit-org-button" disabled={submitting || loading || organizations.length === 0}>{submitting ? "Submitting…" : <><Send size={16}/> Submit Feedback <span>→</span></>}</button><button type="button" className="reset-org-button" onClick={reset}>Reset</button></div></form>
  </div></main></div>;
}
