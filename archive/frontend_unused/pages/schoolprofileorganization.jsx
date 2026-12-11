function SchoolProfile({ school }) {

  return (
    <div className="detail-grid">

      <section className="card">

        <h2>School Profile</h2>

        <div className="profile-grid">

          <div>
            <label>School Name</label>
            <strong>{school.name}</strong>
          </div>

          <div>
            <label>UDISE Code</label>
            <strong>{school.udise}</strong>
          </div>

          <div>
            <label>School Type</label>
            <strong>Government</strong>
          </div>

          <div>
            <label>District</label>
            <strong>Pune</strong>
          </div>

          <div>
            <label>Address</label>
            <strong>{school.location}</strong>
          </div>

          <div>
            <label>School Contact</label>
            <strong>020-24681357</strong>
          </div>

        </div>

      </section>


      <section className="card">

        <h2>Quick Stats</h2>

        <div className="quick-stat">
          👥
          <span>Total Students</span>
          <strong>485</strong>
        </div>

        <div className="quick-stat">
          🍽️
          <span>Today's Meals</span>
          <strong>430</strong>
        </div>

        <div className="quick-stat">
          🚚
          <span>Delivery</span>
          <strong>Received</strong>
        </div>

      </section>

    </div>
  );
}