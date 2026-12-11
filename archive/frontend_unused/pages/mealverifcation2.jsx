function MealVerification() {

  return (
    <section className="card">

      <div className="section-header">
        <h2>Meal Verification Results</h2>
        <button>View All →</button>
      </div>

      <div className="verification">

        <div className="verification-circle">
          <strong>98%</strong>
          <span>Verified</span>
        </div>

        <div className="verification-details">

          <p>
            <span className="dot green"></span>
            Verified
            <strong>423</strong>
          </p>

          <p>
            <span className="dot red"></span>
            Issues
            <strong>7</strong>
          </p>

          <p>
            <span className="dot yellow"></span>
            Pending
            <strong>0</strong>
          </p>

        </div>

      </div>

    </section>
  );
}