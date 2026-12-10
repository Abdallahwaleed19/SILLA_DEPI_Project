import { useState } from "react";
import { Link, NavLink, Route, Routes } from "react-router-dom";
import { Home as HomeIcon, BookOpen, ShoppingCart, UtensilsCrossed, Archive, Globe, Calendar, Menu, X } from "lucide-react";
import Home from "./pages/Home";
import Recipes from "./pages/Recipes";
import RecipeDetail from "./pages/RecipeDetail";
import Cook from "./pages/Cook";
import Pantry from "./pages/Pantry";
import Cart from "./pages/Cart";
import MealOrganizer from "./pages/MealOrganizer";
import MealPlanner from "./pages/MealPlanner";
import SplashScreen from "./components/SplashScreen";
import SillaLogo from "./components/SillaLogo";
import { useSilla } from "./context";

export default function App() {
  const { cart, plan, lang, setLang } = useSilla();
  const [showSplash, setShowSplash] = useState(true);
  const [menuOpen, setMenuOpen] = useState(false);

  const badgeCount = Math.max(cart.length, plan.length);

  return (
    <>
      {showSplash && <SplashScreen onFinish={() => setShowSplash(false)} />}

      <div className="bg-shapes" aria-hidden="true">
        <span className="bg-blob blob-1" />
        <span className="bg-blob blob-2" />
        <span className="bg-blob blob-3" />
        <span className="bg-ring ring-1" />
        <span className="bg-ring ring-2" />
        <span className="bg-dot dot-1" />
        <span className="bg-dot dot-2" />
        <span className="bg-dot dot-3" />
      </div>

      <header className="nav">
        <div className="nav-brand-group">
          <button
            type="button"
            className="mobile-menu-btn"
            aria-label="Toggle navigation menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((o) => !o)}
          >
            {menuOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
          <Link to="/" className="logo" onClick={() => setMenuOpen(false)}>
            <SillaLogo size={38} className="nav-digital-logo" />
            <span className="logo-wordmark">SILLA</span>
          </Link>
        </div>

        <nav aria-label="Main" className={menuOpen ? "open" : ""}>
          <NavLink to="/" end className="nav-pill-link" onClick={() => setMenuOpen(false)}>
            <HomeIcon size={17} strokeWidth={2.2} />
            <span>{lang === "ar" ? "الرئيسية" : "Home"}</span>
          </NavLink>
          <NavLink to="/recipes" className="nav-pill-link" onClick={() => setMenuOpen(false)}>
            <BookOpen size={17} strokeWidth={2.1} />
            <span>{lang === "ar" ? "الأكلات" : "Recipes"}</span>
          </NavLink>
          <NavLink to="/planner" className="nav-pill-link" onClick={() => setMenuOpen(false)}>
            <Calendar size={17} strokeWidth={2.1} />
            <span>{lang === "ar" ? "خطة الوجبات" : "Planner"}</span>
          </NavLink>
          <NavLink to="/cook" className="nav-pill-link" onClick={() => setMenuOpen(false)}>
            <UtensilsCrossed size={17} strokeWidth={2.1} />
            <span>{lang === "ar" ? "المساعد الذكي" : "Let's Cook"}</span>
          </NavLink>
          <NavLink to="/pantry" className="nav-pill-link" onClick={() => setMenuOpen(false)}>
            <Archive size={17} strokeWidth={2.1} />
            <span>{lang === "ar" ? "مخزوني" : "My Pantry"}</span>
          </NavLink>
          <NavLink to="/organizer" className="nav-pill-link" onClick={() => setMenuOpen(false)}>
            <ShoppingCart size={17} strokeWidth={2.1} />
            <span>{lang === "ar" ? "منظم الوجبات" : "Meal Organizer"}</span>
          </NavLink>
        </nav>

        <div className="nav-right">
          <button
            className="lang"
            onClick={() => setLang(lang === "en" ? "ar" : "en")}
            style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}
          >
            <Globe size={14} strokeWidth={2.2} />
            {lang === "en" ? "عربي" : "EN"}
          </button>
          <Link
            to="/organizer"
            className="cart-link"
            aria-label={`Meal Organizer, ${badgeCount} items`}
            onClick={() => setMenuOpen(false)}
          >
            <ShoppingCart size={22} strokeWidth={2.1} color="var(--green)" />
            <span className="count">{badgeCount}</span>
          </Link>
        </div>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/recipes" element={<Recipes />} />
          <Route path="/recipe/:id" element={<RecipeDetail />} />
          <Route path="/planner" element={<MealPlanner />} />
          <Route path="/cook" element={<Cook />} />
          <Route path="/pantry" element={<Pantry />} />
          <Route path="/organizer" element={<MealOrganizer />} />
          <Route path="/cart" element={<MealOrganizer />} />
        </Routes>
      </main>
    </>
  );
}
