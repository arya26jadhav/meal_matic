import React from "react";
import { Apple, Brain, Users } from "lucide-react";
import BrandLogo from "./BrandLogo";
import FoodIllustration from "./FoodIllustration";

export default function AuthLayout({ children }) {
  return (
    <div className="auth-page">
      <section className="auth-left">
        <BrandLogo />

        <div className="hero-content">
          <h1>
            Better Meals.
            <br />
            Healthier Minds.
            <br />
            <span>Brighter Futures.</span>
          </h1>

          <p>
            Smart nutrition planning for
            <br />
            a healthier tomorrow.
          </p>

          <FoodIllustration />
        </div>

        <div className="benefits">
          <div className="benefit">
            <div className="benefit-icon">
              <Apple size={22} strokeWidth={1.8} />
            </div>
            <span>Personalised<br />meal plans</span>
          </div>
          <div className="benefit">
            <div className="benefit-icon">
              <Brain size={22} strokeWidth={1.8} />
            </div>
            <span>Supports student<br />nutrition</span>
          </div>
          <div className="benefit">
            <div className="benefit-icon">
              <Users size={22} strokeWidth={1.8} />
            </div>
            <span>Builds healthier<br />communities</span>
          </div>
        </div>
      </section>

      <section className="auth-right">{children}</section>
    </div>
  );
}
