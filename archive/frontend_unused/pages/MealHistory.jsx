function MealHistory() {

  const history = [
    {
      week: "15 Sep – 21 Sep 2025",
      schools: 12,
      meals: 4820,
      cost: "₹60,250",
      status: "Completed"
    },
    {
      week: "08 Sep – 14 Sep 2025",
      schools: 12,
      meals: 4750,
      cost: "₹59,400",
      status: "Completed"
    },
    {
      week: "01 Sep – 07 Sep 2025",
      schools: 11,
      meals: 4410,
      cost: "₹55,125",
      status: "Completed"
    }
  ];

  return (

    <section className="card history-section">

      <div className="section-header">

        <div>
          <h2>Meal Plan History</h2>
          <span>
            Previously generated and served meal plans
          </span>
        </div>

        <button>
          Filter by date
        </button>

      </div>


      <div className="history-table">

        <div className="history-head">
          <span>Week</span>
          <span>Schools</span>
          <span>Total Meals</span>
          <span>Estimated Cost</span>
          <span>Status</span>
        </div>


        {history.map((item, index) => (

          <div
            className="history-row"
            key={index}
          >

            <span>
              <CalendarDays size={17} />
              {item.week}
            </span>

            <span>{item.schools}</span>

            <span>{item.meals}</span>

            <span>{item.cost}</span>

            <span className="completed">
              {item.status}
            </span>

            <button>
              View →
            </button>

          </div>

        ))}

      </div>

    </section>

  );
}

export default MealPlanning;