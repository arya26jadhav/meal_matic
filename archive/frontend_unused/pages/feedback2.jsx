function SchoolFeedback() {

  const feedback = [
    {
      text: "Good quality food and timely delivery.",
      from: "School Admin",
      date: "18 Sep 2025",
      type: "Positive"
    },
    {
      text: "Dal was slightly salty today.",
      from: "Principal",
      date: "12 Sep 2025",
      type: "Neutral"
    },
    {
      text: "Vegetables were fresh and well cooked.",
      from: "Teacher",
      date: "05 Sep 2025",
      type: "Positive"
    }
  ];

  return (
    <section className="card">

      <div className="section-header">
        <h2>School Feedback</h2>
        <button>View All →</button>
      </div>

      {feedback.map((item, index) => (

        <div className="feedback-row" key={index}>

          <div className="feedback-icon">
            ♥
          </div>

          <div>
            <strong>{item.text}</strong>
            <span>
              From {item.from} · {item.date}
            </span>
          </div>

          <em>{item.type}</em>

        </div>

      ))}

    </section>
  );
}