# SILLA System Architecture

## End-to-End Component & Dependency Diagram

```mermaid
flowchart TD
    User["User Browser<br/>(React + Vite SPA in frontend/)"] -->|"HTTP /api/*"| FastAPI["Backend API<br/>(backend/main.py)"]
    FastAPI -->|"Serves static dist & assets"| User

    subgraph Backend ["backend/"]
        FastAPI --> R_Assist["routes/assistant.py<br/>POST /api/assistant/chat"]
        FastAPI --> R_Search["routes/search.py<br/>POST /api/search"]
        FastAPI --> R_Cart["routes/cart.py<br/>POST /api/cart/generate & compare-stores"]
        FastAPI --> R_Recs["routes/recommendations.py<br/>POST /api/recommendations"]
        FastAPI --> R_Core["routes/recipes.py, catalog.py, health.py"]
        R_Assist --> DBService["services/db_service.py"]
        R_Search --> DBService
        R_Core --> DBService
    end

    subgraph CoreModules ["modules/"]
        NLP["modules/nlp/<br/>Hybrid Retrieval (TF-IDF + FastEmbed) + DomainGuard"]
        REC["modules/recommendation/<br/>RecommendationEngine, CostCalculator, CartBuilder"]
        DS["modules/data_science/<br/>ContentRecommender, CostModel, EDA"]
        DE["modules/data_engineering/<br/>Scrapers, Preprocessing, SQLite/Postgres Pipeline"]
    end

    R_Assist -->|"match_recipe(query)"| NLP
    R_Search -->|"match_recipe(query)"| NLP
    R_Cart -->|"build_cart / compare_stores"| REC
    R_Core -->|"calculate_recipe_cost"| REC
    R_Recs -->|"query"| REC
    R_Recs -->|"recipe_id"| DS

    REC -->|"match_recipe(query)"| NLP
    DS -->|"CostCalculator"| REC

    subgraph DatabaseLayer ["database/ & SQLite Storage"]
        DBCfg["database/config.py<br/>(Centralized DB Path Config)"]
        StagingDB[("modules/data_engineering/database/silla_staging.db<br/>Active Runtime DB")]
        PipelineDB[("modules/data_engineering/database/silla.db<br/>DE Pipeline Output DB")]
        DBCfg --> StagingDB
        DBCfg -.-> PipelineDB
    end

    DBService -->|"Read-only SQLite"| StagingDB
    NLP -->|"Read-only SQLite"| StagingDB
    REC -->|"Read-only SQLite"| StagingDB
    DS -->|"Read-only SQLite"| StagingDB
    DE -->|"Pipeline writes"| PipelineDB
```

## Team Ownership Directory Mapping

| Team / Domain | Official Directory | Key Entry Point |
|---|---|---|
| **Frontend** | `frontend/` | `frontend/src/App.jsx` |
| **Backend API** | `backend/` | `backend/main.py` |
| **NLP & Recipe Matching** | `modules/nlp/` | `modules/nlp/api.py` |
| **Recommendation & Smart Cart** | `modules/recommendation/` | `modules/recommendation/api.py` |
| **Data Engineering** | `modules/data_engineering/` | `modules/data_engineering/run_pipeline.py` |
| **Data Science** | `modules/data_science/` | `modules/data_science/recommender.py` |
| **Shared DB Configuration** | `database/` | `database/config.py` |
| **Integration & E2E Tests** | `tests/integration/` | `tests/integration/test_backend_api.py` |
