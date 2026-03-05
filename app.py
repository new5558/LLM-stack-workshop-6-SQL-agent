import streamlit as st
import os
import pandas as pd
from sqlalchemy import create_engine, text
from openai import OpenAI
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

# OpenAI Client (OpenRouter)
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY"),
)

# Streamlit UI
st.set_page_config(page_title="SQL Query Agent", page_icon="📊", layout="wide")

st.title("🛒 Mock E-commerce SQL Agent")
st.markdown("Ask anything about the mockup store database (Users, Products, Orders)!")


# Function to get schema info
def get_schema():
    schema_query = """
    SELECT table_name, column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position;
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(schema_query), conn)

    schema_text = ""
    for table in df["table_name"].unique():
        cols = df[df["table_name"] == table]
        col_desc = ", ".join(
            [f"{row['column_name']} ({row['data_type']})" for _, row in cols.iterrows()]
        )
        schema_text += f"Table: {table}\nColumns: {col_desc}\n\n"
    return schema_text


# Prompt template
def generate_sql(question, schema):
    prompt = f"""
You are an expert SQL assistant for a PostgreSQL database.
Given the database schema below, convert the user's natural language question into a valid SQL query.
Return ONLY the raw SQL code. No markdown formatting, no explanations.

Schema:
{schema}

User Question: {question}
    """

    response = client.chat.completions.create(
        model="openai/gpt-3.5-turbo",  # Default or fallback
        messages=[{"role": "user", "content": prompt}],
    )
    return (
        response.choices[0]
        .message.content.strip()
        .replace("```sql", "")
        .replace("```", "")
    )


# App Logic
user_query = st.text_input(
    "Enter your question:",
    placeholder="e.g., Who are the top 5 artists by number of tracks?",
)

if user_query:
    try:
        with st.spinner("Generating SQL and searching database..."):
            schema = get_schema()
            sql = generate_sql(user_query, schema)

            st.divider()
            st.subheader("Generated SQL")
            st.code(sql, language="sql")

            with engine.connect() as conn:
                result_df = pd.read_sql(text(sql), conn)

            st.subheader("Results")
            if result_df.empty:
                st.info("Query returned no results.")
            else:
                st.dataframe(result_df)

    except Exception as e:
        st.error(f"Error: {str(e)}")
