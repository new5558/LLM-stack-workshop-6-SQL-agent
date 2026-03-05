import streamlit as st
import os
import json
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

# --- Configuration & Constants ---
MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-4o-mini")

# Few-shot examples for dynamic selection
FEW_SHOT_EXAMPLES = [
    {
        "question": "Show all users from Thailand",
        "sql": "SELECT * FROM users WHERE country = 'Thailand';",
    },
    {
        "question": "How many products do we have in the Electronics category?",
        "sql": "SELECT COUNT(*) FROM products WHERE category = 'Electronics';",
    },
    {
        "question": "What is the total amount spent by Alice?",
        "sql": "SELECT SUM(o.total_amount) FROM orders o JOIN users u ON o.user_id = u.user_id WHERE u.username = 'alice_w';",
    },
    {
        "question": "Which product has the highest stock quantity?",
        "sql": "SELECT name, stock_quantity FROM products ORDER BY stock_quantity DESC LIMIT 1;",
    },
    {
        "question": "List orders with their user's email",
        "sql": "SELECT o.order_id, u.email, o.total_amount FROM orders o JOIN users u ON o.user_id = u.user_id;",
    },
    {
        "question": "Find products that have never been ordered",
        "sql": "SELECT name FROM products WHERE product_id NOT IN (SELECT product_id FROM order_items);",
    },
    {
        "question": "What is the average order value?",
        "sql": "SELECT AVG(total_amount) FROM orders;",
    },
]

# --- Database Tools ---


def execute_sql(query: str):
    """
    Execute a PostgreSQL query and return the results.
    Returns results as a JSON string for the LLM to process.
    """
    try:
        # Security: Basic check to avoid destructive commands (though the user is local, it's good practice)
        forbidden = ["DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE"]
        if any(cmd in query.upper() for cmd in forbidden):
            return "Error: Only SELECT queries are allowed for security reasons."

        with engine.connect() as conn:
            result = pd.read_sql(text(query), conn)
            if result.empty:
                return "Query executed successfully, but returned no rows."
            # Return as JSON string for the LLM
            return result.to_json(orient="records", date_format="iso")
    except Exception as e:
        return f"Error executing SQL: {str(e)}"


# Tool definition for OpenAI API
tools = [
    {
        "type": "function",
        "function": {
            "name": "execute_sql",
            "description": "Execute a PostgreSQL SELECT query against the e-commerce database. Use this tool any time you need to fetch data from the database.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The raw SQL query to execute. Must be a valid PostgreSQL SELECT statement.",
                    },
                },
                "required": ["query"],
            },
        },
    }
]

# --- Context & Prompt Logic ---


def get_table_context():
    """Retrieves schema info and sample data for all tables."""
    schema_query = """
    SELECT table_name, column_name, data_type
    FROM information_schema.columns
    WHERE table_schema = 'public'
    ORDER BY table_name, ordinal_position;
    """
    with engine.connect() as conn:
        df = pd.read_sql(text(schema_query), conn)

    context = "### DATABASE SCHEMA AND SAMPLE DATA\n\n"
    for table in df["table_name"].unique():
        cols = df[df["table_name"] == table]
        col_desc = ", ".join(
            [f"{row['column_name']} ({row['data_type']})" for _, row in cols.iterrows()]
        )
        context += f"**Table: `{table}`**\n"
        context += f"- Columns: {col_desc}\n"

        # Add sample data for "Table's Context" requirement
        try:
            with engine.connect() as conn:
                sample_df = pd.read_sql(text(f"SELECT * FROM {table} LIMIT 3"), conn)
                sample_json = sample_df.to_json(orient="records")
                context += f"- Sample Rows: {sample_json}\n"
        except:
            context += "- Sample Rows: (Unable to fetch sample data)\n"
        context += "\n"
    return context


def select_dynamic_examples(query: str, n=2):
    """Selects the most relevant few-shot examples based on keyword overlap."""
    query_tokens = set(query.lower().split())
    example_scores = []

    for ex in FEW_SHOT_EXAMPLES:
        ex_tokens = set(ex["question"].lower().split())
        score = len(query_tokens.intersection(ex_tokens))
        example_scores.append((score, ex))

    # Sort by overlap score descending
    example_scores.sort(key=lambda x: x[0], reverse=True)
    selected = [s[1] for s in example_scores[:n]]

    examples_text = "### RELEVANT EXAMPLES\n\n"
    for ex in selected:
        examples_text += f"- Question: {ex['question']}\n  SQL: `{ex['sql']}`\n"
    return examples_text


# --- Streamlit UI ---
st.set_page_config(page_title="AI SQL Analyst", page_icon="🕵️", layout="wide")

st.title("🕵️ AI SQL Analyst")
st.markdown(
    """
This agent can browse your database, execute queries, and answer complex questions using:
- **Tool Calling**: It chooses when and what to query.
- **Dynamic Few-Shot**: It learns from relevant examples.
- **Table Context**: It understands schema and data patterns via sample rows.
"""
)

# Sidebar
with st.sidebar:
    st.header("Settings")
    st.info(f"Using Model: `{MODEL_NAME}`")

    if st.button("Refresh Schema Context"):
        st.session_state.schema_context = get_table_context()
        st.success("Schema updated!")

    if "schema_context" not in st.session_state:
        st.session_state.schema_context = get_table_context()

    with st.expander("View Database Context"):
        st.markdown(st.session_state.schema_context)

# Chat Interface
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# User Input
if prompt := st.chat_input("Ask a question about your data..."):
    # Clear previous assistant messages for a fresh run (optional, but good for single-task agents)
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Prepare Contexts
    dynamic_examples = select_dynamic_examples(prompt)

    # Strict Global System Prompt
    system_prompt = f"""
You are a professional SQL Data Analyst for a PostgreSQL database. 
Your goal is to answer user questions accurately by generating and executing SQL queries.

{st.session_state.schema_context}

{dynamic_examples}

BUSINESS LOGIC & SAFETY RULES:
1. **PostgreSQL Syntax**: ALWAYS use PostgreSQL-compliant SQL.
2. **Result Limit**: ALWAYS include `LIMIT 100` in your queries to prevent overwhelming the application.
3. **Soft Deletes**: Always add `WHERE is_deleted = FALSE` to any query involving the `users` table.
4. **Net Revenue Calculation**: When asked for 'Net Revenue', you MUST calculate it as `(gross_amount - refund_amount)`.
5. **Session Mapping**: To connect users and purchases/orders, always join through the `user_sessions` mapping table (instead of direct joins if applicable).

STRICT OPERATING RULES:
1. ALWAYS use the `execute_sql` tool to get data. Never make up results.
2. ONLY use SELECT statements. 
3. If the user asks for something not possible given the schema, explain why.
4. When you receive data from the tool, provide a clear, user-friendly summary of the findings.
5. If you need to join tables, follow the Session Mapping rules above.
6. If the query returns 'no rows', let the user know explicitly.
7. Don't show raw JSON results to the user; format them nicely in your final response.

Think step-by-step about what data you need to answer the question.
"""

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]

    # Agent Loop
    with st.chat_message("assistant"):
        status = st.status("Solving your question...", expanded=True)

        # Initial AI Call
        response = client.chat.completions.create(
            model=MODEL_NAME, messages=messages, tools=tools, tool_choice="auto"
        )

        response_message = response.choices[0].message
        messages.append(response_message)

        # Process tool calls
        if response_message.tool_calls:
            for tool_call in response_message.tool_calls:
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)

                status.write(f"🔍 Determining query for `{function_name}`...")
                query = function_args.get("query")
                status.code(query, language="sql")

                # Execute tool
                tool_result = execute_sql(query)

                # Update status
                status.write("✅ Query executed. Analyzing results...")

                messages.append(
                    {
                        "tool_call_id": tool_call.id,
                        "role": "tool",
                        "name": function_name,
                        "content": tool_result,
                    }
                )

            # Get final summary from AI
            final_response = client.chat.completions.create(
                model=MODEL_NAME, messages=messages
            )
            final_content = final_response.choices[0].message.content
        else:
            final_content = response_message.content

        status.update(label="Analysis complete!", state="complete", expanded=False)
        st.markdown(final_content)
        st.session_state.messages.append(
            {"role": "assistant", "content": final_content}
        )
