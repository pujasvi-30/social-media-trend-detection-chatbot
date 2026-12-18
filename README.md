# MedAlert

**A social media monitoring and signal detection tool for identifying potential medication-related safety concerns.**

MedAlert analyses social media discussions to identify emerging patterns that may be relevant to medication safety. It processes posts, groups related discussions, identifies potential safety signals and presents the findings through an interactive dashboard for analyst review.

The project was developed as a hackathon submission, with a focus on making large volumes of unstructured social media data easier to explore and interpret.

## What does MedAlert do?

MedAlert provides a workflow for examining social media data and identifying potentially relevant medication-related discussions.

Its main capabilities include:

- **Data processing:** Normalises incoming social media posts and prepares them for analysis.
- **Text classification:** Categorises posts using the configured classification pipeline.
- **Semantic clustering:** Groups posts with similar content to identify recurring themes.
- **Episode detection:** Identifies related discussions occurring over time.
- **Signal identification:** Surfaces candidate signals based on the available evidence and scoring criteria.
- **Evidence exploration:** Allows analysts to examine the posts supporting each candidate signal.
- **Analyst review:** Supports review decisions and maintains a history of review activity.

## Dashboard

The dashboard provides a central interface for exploring processed results, reviewing candidate episodes and examining the evidence behind surfaced signals.

It also supports filtering and analyst review of the available results.

## How it works

The overall workflow consists of the following stages:

1. **Data ingestion** – Social media datasets are loaded into the processing pipeline.
2. **Preprocessing** – Posts are normalised and prepared for further analysis.
3. **Classification** – Posts are assigned relevant categories.
4. **Clustering** – Semantically related posts are grouped together.
5. **Episode and signal detection** – Related discussions are examined over time to identify candidate episodes and potential signals.
6. **Analyst review** – Results and supporting evidence are presented through the dashboard.

## Technology Stack

- **Backend:** Python
- **Frontend:** HTML, CSS and JavaScript
- **Database:** PostgreSQL
- **Data processing:** Pandas, scikit-learn
- **Machine learning:** PyTorch, Sentence Transformers
- **Deployment:** Docker and Docker Compose
- **LLM integration:** Configurable provider adapters

## Running the Project

### Requirements

- Python 3.10 or later
- Docker Engine or Docker Desktop
- Docker Compose v2.24 or later

### Start the application

Extract the project and open a terminal in its root directory.

Run:

```bash
python3 setup_postgres.py start
```

On Windows:

```bash
py -3 setup_postgres.py start
```

Alternatively, use the supplied startup scripts:

- Linux/macOS: `bash start-postgres.sh`
- Windows: `start-postgres.bat`

Once the application starts, open:

http://127.0.0.1:8000

The package includes a precomputed demonstration analysis, which can be viewed without making an LLM API call.

For detailed instructions on database setup, importing existing results, processing new datasets, configuring API providers and backing up data, see **[DEPLOYMENT.md](DEPLOYMENT.md)**.

## Database

MedAlert uses PostgreSQL to store datasets, processing runs, posts, classifications, clusters, detected episodes, signal evidence and analyst-review history.

Completed runs are loaded into the dashboard from the database. Intermediate processing files and optional exports are handled separately.

## Limitations and Responsible Use

MedAlert is a research prototype intended for exploratory analysis and analyst decision support.

Its candidate signals are not confirmed adverse drug reactions or clinical conclusions. Results require appropriate human assessment and validation.

The system has not been clinically validated or certified for enterprise safety operations. Its performance may vary depending on the dataset, configuration and processing methods.

## Project Status

Developed as a hackathon project. The current submission includes a PostgreSQL-backed implementation, a web dashboard, a configurable processing pipeline and automated tests.

Further validation and deployment testing are needed before use in a production environment.
