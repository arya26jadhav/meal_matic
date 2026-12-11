function MealSchedule() {

  const meals = [
    ["Monday", "22 Sep", "Rice + Dal + Vegetable"],
    ["Tuesday", "23 Sep", "Roti + Chole + Salad"],
    ["Wednesday", "24 Sep", "Rice + Rajma + Vegetable"],
    ["Thursday", "25 Sep", "Rice + Sambar + Vegetable"],
    ["Friday", "26 Sep", "Rice + Dal + Vegetable"],
    ["Saturday", "27 Sep", "Roti + Dal + Salad"],
    ["Sunday", "28 Sep", "Khichdi + Vegetable"]
  ];

  return (
    <section className="card">

      <div className="section-header">
        <div>
          <h2>Meal Schedule</h2>
          <span>Meals planned for this school</span>
        </div>

        <button>View Full Schedule →</button>
      </div>

      <div className="meal-schedule">

        {meals.map((meal, index) => (

          <div className="meal-day" key={index}>

            <div>
              <strong>{meal[0]}</strong>
              <span>{meal[1]}</span>
            </div>

            <div className="meal-food">
              🍛
            </div>

            <strong>{meal[2]}</strong>

          </div>

        ))}

      </div>

    </section>
  );
}