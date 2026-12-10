import { useEffect, useState } from "react";
import { Soup, Salad, CookingPot, Sparkles } from "lucide-react";
import SillaLogo from "./SillaLogo";

export default function SplashScreen({ onFinish }) {
  const [exiting, setExiting] = useState(false);
  const [hidden, setHidden] = useState(false);

  useEffect(() => {
    const t1 = setTimeout(() => setExiting(true), 1750);
    const t2 = setTimeout(() => {
      setHidden(true);
      if (onFinish) onFinish();
    }, 2250);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
    };
  }, [onFinish]);

  if (hidden) return null;

  const dismiss = () => {
    setExiting(true);
    setTimeout(() => {
      setHidden(true);
      if (onFinish) onFinish();
    }, 350);
  };

  return (
    <div
      className={`splash-overlay ${exiting ? "splash-exit" : ""}`}
      onClick={dismiss}
      role="status"
      aria-label="Loading SILLA"
    >
      <div className="splash-orb orb-1" />
      <div className="splash-orb orb-2" />
      <div className="splash-orb orb-3" />

      <div className="splash-float-icon icon-a" aria-hidden="true">
        <Soup size={24} strokeWidth={1.9} />
      </div>
      <div className="splash-float-icon icon-b" aria-hidden="true">
        <Salad size={24} strokeWidth={1.9} />
      </div>
      <div className="splash-float-icon icon-c" aria-hidden="true">
        <CookingPot size={24} strokeWidth={1.9} />
      </div>
      <div className="splash-float-icon icon-d" aria-hidden="true">
        <Sparkles size={22} strokeWidth={1.9} />
      </div>

      <div className="splash-core">
        <div className="splash-plates-stage" aria-hidden="true">
          <div className="splash-plate-ring outer-plate" />
          <div className="splash-digital-badge">
            <div className="splash-ring-pulse" />
            <SillaLogo size={88} />
          </div>
          <span className="splash-mini-dish dish-left">
            <Soup size={17} />
          </span>
          <span className="splash-mini-dish dish-right">
            <Salad size={17} />
          </span>
        </div>

        <h1 className="splash-title">SILLA</h1>
        <p className="splash-subtitle-en">
          From Cravings to Smart Cart — Your AI Kitchen Companion
        </p>
        <p className="splash-subtitle-ar" dir="rtl">
          من نفسك في الأكلة... لمقاديرك وسلتك الذكية في ثواني
        </p>

        <div className="splash-progress-track">
          <div className="splash-progress-fill" />
        </div>
      </div>
    </div>
  );
}
