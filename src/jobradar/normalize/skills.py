"""Rule-based skill extraction from title + description (free, no AI)."""

from __future__ import annotations

from .text import contains_word, fold

# Canonical name -> aliases, matched as whole words, case-insensitive. Diacritics are NOT folded here:
# folding would turn Czech "růst" (growth) into "rust". Write Czech aliases with their diacritics.
SKILLS: dict[str, tuple[str, ...]] = {
    # Languages
    "Python": ("python", "python3"),
    "SQL": ("sql",),
    "Java": ("java",),
    "Scala": ("scala",),
    "Go": ("golang", "go lang"),
    "Rust": ("rust",),
    "C++": ("c++", "cpp"),
    "C#": ("c#", ".net", "dotnet"),
    "JavaScript": ("javascript",),
    "TypeScript": ("typescript",),
    "R": ("r language", "rstudio"),
    "Bash": ("bash", "shell scripting"),
    # ML / AI
    "Machine Learning": ("machine learning", "strojové učení", "ml"),
    "Deep Learning": ("deep learning",),
    "LLM": ("llm", "llms", "large language model", "large language models", "genai", "generative ai"),
    "RAG": ("rag", "retrieval augmented generation"),
    "NLP": ("nlp", "natural language processing"),
    "Computer Vision": ("computer vision", "opencv"),
    "PyTorch": ("pytorch", "torch"),
    "TensorFlow": ("tensorflow", "keras"),
    "scikit-learn": ("scikit-learn", "sklearn"),
    "Hugging Face": ("hugging face", "huggingface", "transformers"),
    "LangChain": ("langchain", "langgraph"),
    "LlamaIndex": ("llamaindex", "llama index"),
    "OpenAI API": ("openai",),
    "Claude API": ("anthropic", "claude"),
    "Vector DB": ("vector database", "pinecone", "weaviate", "qdrant", "milvus", "pgvector", "chromadb"),
    "pandas": ("pandas",),
    "NumPy": ("numpy",),
    "Jupyter": ("jupyter",),
    # MLOps / data
    "MLOps": ("mlops", "ml ops", "llmops"),
    "MLflow": ("mlflow",),
    "Kubeflow": ("kubeflow",),
    "Airflow": ("airflow",),
    "Spark": ("spark", "pyspark", "databricks"),
    "Kafka": ("kafka",),
    "dbt": ("dbt",),
    "Snowflake": ("snowflake",),
    "BigQuery": ("bigquery",),
    "ETL": ("etl", "elt"),
    "Power BI": ("power bi", "powerbi"),
    "Tableau": ("tableau",),
    # Infra / DevOps
    "Docker": ("docker", "containers", "kontejnery", "kontejnerizace"),
    "Kubernetes": ("kubernetes", "k8s", "openshift"),
    "Terraform": ("terraform",),
    "Ansible": ("ansible",),
    "Helm": ("helm",),
    "CI/CD": ("ci/cd", "cicd", "github actions", "gitlab ci", "jenkins", "argocd"),
    "Linux": ("linux",),
    "AWS": ("aws", "amazon web services", "sagemaker"),
    "Azure": ("azure",),
    "GCP": ("gcp", "google cloud", "vertex ai"),
    "Prometheus": ("prometheus", "grafana"),
    "Git": ("git",),
    # Backend / DB
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Flask": ("flask",),
    "REST API": ("rest api", "restful"),
    "PostgreSQL": ("postgresql", "postgres"),
    "MongoDB": ("mongodb", "mongo"),
    "Redis": ("redis",),
    "Elasticsearch": ("elasticsearch", "opensearch"),
}

# Ordering for display: ML/AI and MLOps first, then the rest in dictionary order.
_PRIORITY = {name: i for i, name in enumerate(SKILLS)}


def extract_skills(title: str, description: str, known: list[str] | None = None, limit: int = 12) -> list[str]:
    text = f"{title}\n{description}".lower()
    found: list[str] = []
    for canonical, aliases in SKILLS.items():
        if any(contains_word(text, alias) for alias in aliases):
            found.append(canonical)
    for skill in known or []:
        name = skill.strip()
        if name and not any(fold(name) == fold(f) for f in found):
            # Map source-provided names onto canonical ones when possible.
            mapped = next((c for c, al in SKILLS.items() if fold(name) == fold(c) or fold(name) in al), name)
            if mapped not in found:
                found.append(mapped)
    found.sort(key=lambda s: _PRIORITY.get(s, len(_PRIORITY)))
    return found[:limit]
