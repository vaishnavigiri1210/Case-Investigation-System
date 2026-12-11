# 🚔 Police Case Linking and Cross-Station Investigation Coordination System

An AI/ML-powered web application designed to identify potentially related First Information Report (FIR) cases and support investigation coordination across multiple police stations.

The system combines **Discrete Mathematics, Set Theory, Graph Theory, Machine Learning, and Database Management** to provide intelligent case analysis and investigation support.

---

## 📌 Project Overview

The Police Case Linking and Cross-Station Investigation Coordination System is designed to help authorized police officers identify similarities between FIR records, visualize relationships between cases, and coordinate investigations across different police stations.

It provides a centralized platform for:

- FIR Management
- Mathematical Case Linking
- AI/ML-Based Case Relationship Prediction
- Graph-Based Case Analysis
- Crime Pattern Analysis
- Cross-Station Investigation Coordination
- Court Tracking
- Intelligence Dashboard

**Note:** The system is an academic decision-support project. Its predictions do not establish criminal responsibility or prove that two cases are connected.

---

## 🎯 Project Objectives

- Identify potentially related FIR cases using mathematical similarity techniques.
- Apply Set Theory and Jaccard Similarity to compare FIR attributes.
- Implement Graph Theory algorithms for relationship analysis.
- Integrate Machine Learning for predicting potential case relationships.
- Enable coordination between multiple police stations.
- Implement role-based authentication and authorization.
- Provide centralized FIR and investigation management.

---

## 🛠️ Technologies Used

### Frontend
- HTML5
- CSS3
- JavaScript
- Bootstrap 5
- Cytoscape.js
- Chart.js (where included)

### Backend
- Python
- FastAPI
- SQLAlchemy
- Pydantic
- JWT Authentication

### Database
- MySQL

### Machine Learning & Data Processing
- Scikit-learn
- Pandas
- NumPy
- Joblib

---

## 🧩 Main Modules

### 1. Authentication & Role Management
Three primary user roles:

- **ADMIN:** System-wide access, station management, officer management, and administrative dashboards.
- **STATION_OFFICER:** Station-level access, coordination requests, and court tracking.
- **INVESTIGATOR:** FIR management, investigation updates, and case-link review.

### 2. FIR Management
Maintains structured FIR information, including:
- FIR registration details
- Crime type and category
- Incident date and location
- Suspect and accused information
- Vehicle details
- Evidence information
- Modus Operandi
- Investigation details

### 3. Mathematical Case Linking
Uses mathematical similarity techniques to identify potentially related FIR records.

**Jaccard Similarity:**

J(A,B) = |A ∩ B| / |A ∪ B|

**Feature Weights:**

| Feature | Weight |
|---|---:|
| Persons | 0.30 |
| Vehicles | 0.25 |
| Evidence | 0.20 |
| Locations | 0.15 |
| Modus Operandi | 0.10 |

Weighted Similarity:

Math Score = Σ (Weight × Feature Similarity)

### 4. Machine Learning Module
Uses labelled FIR-pair data to predict potential relationships between cases.

Relationship categories:
- STRONG
- PARTIAL
- NON_MATCH

ML Score = P(STRONG) + P(PARTIAL)

The module supports mathematical case linking through ML-based predictions.

### 5. Final Review Score
Combines mathematical similarity and ML predictions:

Final Review Score = (0.60 × Math Score) + (0.40 × ML Score)

The score helps investigators prioritize candidate case relationships for human review.

### 6. Graph Analysis
Uses Graph Theory to represent relationships between FIR records.

- **BFS:** Breadth-First Search
- **DFS:** Depth-First Search
- **Connected Components**
- **Articulation Points**
- **Bridges**

Cytoscape.js is used for interactive graph visualization.

### 7. Crime Pattern Analysis
Supports the analysis of recurring crime trends using FIR attributes such as crime category, incident location, date, time, and Modus Operandi.

### 8. Cross-Station Coordination
Supports investigation coordination through:

Request Types:
- REFERRAL
- TRANSFER
- EVIDENCE

Request Statuses:
- PENDING
- APPROVED
- REJECTED
- COMPLETED
- CANCELLED

### 9. Court Tracking
Maintains court-related information associated with FIR records, including case status and remarks.

### 10. Intelligence Dashboard
Provides summarized information about FIR records, case links, investigation activities, and review statuses.

---

## 📐 Discrete Mathematics Concepts

| Concept | Application |
|---|---|
| Set Theory | Representing FIR attributes |
| Set Intersection | Finding common FIR attributes |
| Set Union | Finding unique FIR attributes |
| Jaccard Similarity | Measuring FIR similarity |
| Weighted Similarity | Combining feature similarities |
| Graph Theory | Representing FIR relationships |
| BFS & DFS | Graph traversal |
| Connected Components | Identifying connected case groups |
| Articulation Points | Finding important connecting vertices |
| Bridges | Identifying important connecting edges |
| Relations | Representing potential FIR relationships |

---

## 🗄️ Database Overview

The project uses MySQL as its relational database.

Previously defined database entities include:

- Users
- Police Stations
- FIR Records
- Persons
- Evidence
- Case Links
- Case Link Reviews
- Coordination Requests
- Court Cases

SQLAlchemy handles database interactions, while Pydantic supports request and response validation.

---

## 📂 Project Structure

The project includes the following major components:

```text
Police-Case-Investigation-System/
│
├── backend/
│   ├── app/
│   ├── routers/
│   ├── models/
│   └── services/
│
├── frontend/
│   ├── assets/
│   │   └── js/
│   ├── css/
│   └── js/
│
├── ai_ml/
│   ├── dataset/
│   │   └── fir_pair_dataset.csv
│   │
│   └── models/
│       └── saved_models/
│           ├── best_model.joblib
│           └── model_metadata.json
│
├── database_final.sql
├── requirements.txt
├── .env
└── README.md
```

*Note: This is an illustrative structure. Refer to the actual repository for the complete directory structure.*

---

## ⚙️ Installation & Setup

### Prerequisites

Install the following:

- Python 3.10 or compatible version
- MySQL Server
- MySQL Workbench (Optional)
- Visual Studio Code
- Git (Optional)

Verify installations:

```bash
python --version
mysql --version
```

### Step 1: Clone the Repository

```bash
git clone https://github.com/vaishnavigiri1210/Case-Investigation-System.git
```

Navigate to the project directory:

```bash
cd Case-Investigation-System
```

### Step 2: Create a Virtual Environment

```bash
python -m venv .venv
```

Activate it using PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

If PowerShell blocks script execution:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again.

### Step 3: Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 4: Configure MySQL Database

Start MySQL Server and execute:

```sql
CREATE DATABASE `case-system`;

SHOW DATABASES;

USE `case-system`;
```

### Step 5: Configure Environment Variables

Create a `.env` file in the project root.

Example configuration:

```env
DB_HOST=localhost
DB_PORT=3307
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=case-system
```

Alternatively, if the backend expects a SQLAlchemy database URL:

```env
DATABASE_URL=mysql+pymysql://root:your_mysql_password@localhost:3307/case-system
```

**Important:** Use the exact environment variable names, port, and database driver expected by the backend configuration. Never commit actual passwords, authentication secrets, or private credentials.

### Step 6: Initialize Database

Run the database initialization or migration process provided by the project.

If the project includes an SQL initialization file, import it into the configured database as required.

Verify the tables:

```sql
USE `case-system`;
SHOW TABLES;
```

### Step 7: Start FastAPI Backend

Activate the virtual environment and start the backend using its configured application entry point.

Example:

```bash
uvicorn main:app --reload
```

If the application uses a package-based entry point, replace the module path accordingly.

### Step 8: Access the Application

FastAPI Server:

http://127.0.0.1:8000

Swagger API Documentation:

http://127.0.0.1:8000/docs

Alternative API Documentation:

http://127.0.0.1:8000/redoc

Open the frontend using its configured serving method.

---

## 🤖 Machine Learning Dataset & Model

The project includes the following previously defined ML resources:

**Training Dataset:**

`ai_ml/dataset/fir_pair_dataset.csv`

**Saved Model:**

`ai_ml/models/saved_models/best_model.joblib`

**Model Metadata:**

`ai_ml/models/saved_models/model_metadata.json`

The ML component processes FIR-pair features and predicts potential case relationship categories.

---

## 🔐 Security Features

- JWT-based authentication
- Role-Based Access Control (RBAC)
- Station-based data visibility
- Request validation
- Protected backend endpoints
- Restricted access to sensitive modules

Backend authorization is responsible for enforcing access permissions.

---

## ⚠️ Limitations

- Case-linking accuracy depends on the quality and completeness of FIR data.
- Similarity scores indicate potential relationships, not proof.
- ML predictions depend on the quality of training data.
- Missing or inconsistent records may affect results.
- Human verification is necessary before accepting candidate case relationships.

---

## 🚀 Future Scope

- Integration with authorized police information systems.
- Advanced entity resolution.
- Multilingual FIR processing.
- Explainable Machine Learning.
- Advanced Graph Analytics.
- Real-time investigation coordination.
- Improved data-quality validation.
- Large-scale performance optimization.

---

## 📌 Data Disclaimer

This project is developed for academic and educational purposes.

Any synthetic or demonstration FIR records used for development, testing, or demonstration are not genuine police records.

The system does not independently establish criminal responsibility, verify allegations, or replace official police investigation procedures.

All predictions and candidate case links must be reviewed by authorized personnel.

---

## 👩‍💻 Author

**Vaishnavi Gangagir Giri**

GitHub: [@vaishnavigiri1210](https://github.com/vaishnavigiri1210)

---

## ⭐ Conclusion

The Police Case Linking and Cross-Station Investigation Coordination System demonstrates the practical application of Discrete Mathematics, Graph Theory, Machine Learning, and modern web technologies in investigation-support workflows.

By combining mathematical similarity, ML-based predictions, graph algorithms, and centralized case management, the project aims to assist authorized investigators in identifying potentially related FIR records and coordinating investigations across multiple police stations.

**Built with Python, FastAPI, MySQL, Machine Learning, and Graph Theory.**