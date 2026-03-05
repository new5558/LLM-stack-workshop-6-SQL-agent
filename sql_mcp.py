import os
import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text
from openai import OpenAI
from sklearn.metrics.pairwise import cosine_similarity
from fastmcp import FastMCP
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Database configuration
DB_USER = os.getenv("POSTGRES_USER", "postgres")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD", "1234")
DB_HOST = os.getenv("POSTGRES_HOST", "postgresql")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "chinook")

# Database connection
DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DATABASE_URL)

# OpenAI Client (OpenRouter) — used for embeddings
or_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY"),
)

EMBED_MODEL = "nvidia/llama-nemotron-embed-vl-1b-v2:free"


# ==========================================
# Embedding & Schema Precomputation
# ==========================================
def get_embedding(text_input):
    """Get embedding vector from OpenRouter embedding model."""
    response = or_client.embeddings.create(
        model=EMBED_MODEL,
        input=text_input,
        encoding_format="float",
    )
    return response.data[0].embedding


def build_table_descriptions():
    """Build human-readable descriptions for each table."""
    schema_query = """
    SELECT table_name, column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position;
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(schema_query), conn)

    table_names = []
    table_descriptions = []

    for table in df["table_name"].unique():
        cols = df[df["table_name"] == table]
        col_desc = ", ".join(
            [f"{row['column_name']} ({row['data_type']})" for _, row in cols.iterrows()]
        )
        desc = f"Table: {table}\n"
        desc += f"Columns: {col_desc}\n"

        try:
            with engine.connect() as conn:
                sample_df = pd.read_sql(text(f"SELECT * FROM {table} LIMIT 3"), conn)
                sample_json = sample_df.to_json(orient="records")
                desc += f"Sample Rows: {sample_json}\n"
        except:
            desc += "Sample Rows: (Unable to fetch sample data)\n"

        table_names.append(table)
        table_descriptions.append(desc)

    return table_names, table_descriptions


# Precompute schema embeddings at module load
print("🔄 Building table descriptions and computing embeddings...")
table_names, table_descriptions = build_table_descriptions()
schema_embeddings = [get_embedding(desc) for desc in table_descriptions]
print(f"✅ Loaded {len(table_names)} tables: {table_names}")


# ==========================================
# FastMCP Server
# ==========================================
mcp = FastMCP("SQL Agent MCP Server")


@mcp.tool()
def search_tables(question: str, top_k: int = 3) -> str:
    """
    Search for relevant database tables based on a natural language question.
    Returns the schema (columns, types, sample rows) for the most relevant tables.
    Use this tool FIRST before writing any SQL query to understand the database schema.
    """
    question_embedding = get_embedding(question)

    similarities = cosine_similarity([question_embedding], schema_embeddings)[0]
    top_indices = np.argsort(similarities)[::-1][:top_k]

    retrieved_schemas = []
    for idx in top_indices:
        retrieved_schemas.append(table_descriptions[idx])

    return "\n".join(retrieved_schemas)


@mcp.tool()
def execute_sql(query: str) -> str:
    """
    Execute a PostgreSQL SELECT query against the e-commerce database.
    Use this tool AFTER calling search_tables to understand the schema.
    Only SELECT queries are allowed for security reasons.
    """
    try:
        forbidden = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE"]
        if any(cmd in query.upper() for cmd in forbidden):
            return "Error: Only SELECT queries are allowed for security reasons."

        with engine.connect() as conn:
            result = pd.read_sql(text(query), conn)
            if result.empty:
                return "Query executed successfully, but returned no rows."
            return result.to_json(orient="records", date_format="iso")
    except Exception as e:
        return f"Error executing SQL: {str(e)}"


# Expose as HTTP app for uvicorn
app = mcp.http_app()
