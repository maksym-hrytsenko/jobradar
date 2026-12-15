"""Rule-based skill extraction from title + description (free, no AI)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from .text import contains_word, fold, inflected

# Canonical name -> aliases, matched as whole words, case-insensitive. Diacritics are NOT folded here:
# folding would turn Czech "růst" (growth) into "rust". Write Czech aliases with their diacritics.
# The case forms "-u" and "-em" ("v Pythonu", "s Dockerem") are added automatically.
SKILLS: dict[str, tuple[str, ...]] = {
    # Languages
    "Python": ("python", "python3"),
    "SQL": ("sql",),
    "Java": ("java", "javě", "javy", "javu", "javou", "spring boot"),
    "Scala": ("scala",),
    "Go": ("golang", "go lang"),
    "Rust": ("rust",),
    "C++": ("c++", "cpp"),
    "C#": ("c#", ".net", "dotnet"),
    "JavaScript": ("javascript",),
    "TypeScript": ("typescript",),
    "R": ("r language", "rstudio"),
    "Bash": ("bash", "shell scripting"),
    "Kotlin": ("kotlin",),
    "PHP": ("php",),
    # ML / AI
    "Machine Learning": ("machine learning", "strojové učení", "strojového učení", "strojovém učení", "strojovým učením", "ml"),
    "Deep Learning": ("deep learning",),
    "LLM": ("llm", "llms", "language model", "language models", "jazykové modely", "jazykových modelů",
            "jazykovými modely", "jazykovém modelu", "genai", "gen ai", "generative ai", "generativní ai"),
    "RAG": ("rag", "retrieval augmented generation"),
    # Named so that the skill itself does not count as one more stack word in the filter.
    "Agents": ("ai agent", "ai agents", "ai agenti", "ai agentů", "ai agenty", "ai agentech", "agentic", "agentní",
               "agentních", "multi-agent", "agent frameworks"),
    "MCP": ("mcp", "model context protocol"),
    "Prompting": ("prompt engineering", "prompting", "prompts", "prompty", "promptů", "prompt design"),
    "Fine-tuning": ("fine-tuning", "finetuning", "fine-tune"),
    "Evals": ("evals", "llm evaluation", "model evaluation", "evaluation pipelines", "evaluation frameworks"),
    "AI coding tools": ("claude code", "github copilot", "copilot", "codex", "cursor"),
    "NLP": ("nlp", "natural language processing"),
    "Computer Vision": ("computer vision", "opencv"),
    "PyTorch": ("pytorch", "torch"),
    "TensorFlow": ("tensorflow", "keras"),
    "scikit-learn": ("scikit-learn", "sklearn"),
    "Hugging Face": ("hugging face", "huggingface", "transformers"),
    "LangChain": ("langchain", "langgraph"),
    "CrewAI / AutoGen": ("crewai", "autogen", "semantic kernel"),
    "LlamaIndex": ("llamaindex", "llama index"),
    "OpenAI API": ("openai", "chatgpt"),
    "Claude API": ("anthropic", "claude"),
    "Vector DB": ("vector database", "vector databases", "vector db", "vector store", "vector search", "vektorové databáze",
                  "vektorovými databázemi", "embeddings", "pinecone", "weaviate", "qdrant", "milvus", "pgvector", "chromadb"),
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
    "Docker": ("docker", "containers", "containerization", "containerized", "kontejnery", "kontejnerizace"),
    "Kubernetes": ("kubernetes", "k8s", "openshift"),
    "Terraform": ("terraform",),
    "IaC": ("infrastructure as code", "infrastructure-as-code", "iac", "bicep", "cloudformation", "pulumi"),
    "Ansible": ("ansible",),
    "Helm": ("helm",),
    "CI/CD": ("ci/cd", "cicd", "github actions", "gitlab ci", "jenkins", "argocd", "azure devops"),
    "Linux": ("linux",),
    "AWS": ("aws", "amazon web services", "sagemaker"),
    "Azure": ("azure",),
    "Azure DevOps": ("azure devops",),
    "GCP": ("gcp", "google cloud", "vertex ai"),
    "Prometheus": ("prometheus", "grafana", "datadog", "opentelemetry"),
    "Git": ("git", "gitlab"),
    # Backend / DB
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Flask": ("flask",),
    "REST API": ("rest api", "rest apis", "restful"),
    "React": ("react", "react.js", "reactjs", "next.js", "nextjs"),
    "Node.js": ("node.js", "nodejs", "nestjs"),
    "Angular / Vue": ("angular", "vue", "vue.js"),
    "Microservices": ("microservices", "microservice", "mikroslužby", "mikroslužeb"),
    "RabbitMQ": ("rabbitmq",),
    "Automated tests": ("pytest", "unit tests", "unit testing", "automated tests", "automated testing", "test automation",
                        "automatizované testy", "automatické testy", "selenium", "playwright", "cypress"),
    "Workflow automation": ("n8n", "power automate", "power platform", "zapier", "make.com"),
    "PostgreSQL": ("postgresql", "postgres"),
    "MongoDB": ("mongodb", "mongo"),
    "Redis": ("redis",),
    "Elasticsearch": ("elasticsearch", "opensearch"),
}

# Ordering for display: ML/AI and MLOps first, then the rest in dictionary order.
_PRIORITY = {name: i for i, name in enumerate(SKILLS)}


def extract_skills(title: str, description: str, known: list[str] | None = None, limit: int | None = 12) -> list[str]:
    text = f"{title}\n{description}".lower()
    found: list[str] = []
    for canonical, aliases in SKILLS.items():
        if any(contains_word(text, form) for alias in aliases for form in inflected(alias)):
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


def count_skills(vacancies: Iterable[tuple[str, str, list[str]]], min_text: int = 400) -> tuple[Counter[str], int, int]:
    """In how many vacancies each skill is named: (counts, vacancies counted, vacancies left out).

    Worked out from the texts each time, so a new word in SKILLS counts in old vacancies too. Ads of which only
    a snippet is known are left out: what they do not mention says nothing."""
    counts: Counter[str] = Counter()
    counted = short = 0
    for title, description, known in vacancies:
        if len(description) < min_text:
            short += 1
            continue
        counted += 1
        counts.update(s for s in extract_skills(title, description, known, limit=None) if s in SKILLS)
    return counts, counted, short
