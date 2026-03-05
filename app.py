import streamlit as st
import os
import json
import asyncio
import numpy as np
from openai import OpenAI
from sklearn.metrics.pairwise import cosine_similarity
from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

# Load environment variables
load_dotenv()

# --- Configuration & Constants ---
MODEL_NAME = os.getenv("MODEL_NAME", "z-ai/glm-4.5-air:free")
EMBED_MODEL = "nvidia/llama-nemotron-embed-vl-1b-v2:free"
MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://mcp-sql-server:8000/mcp")

# OpenAI Client (OpenRouter)
client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY"),
)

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


# ==========================================
# Embedding-based Few-Shot Example Selection
# ==========================================
def get_embedding(text_input):
    """Get embedding vector from OpenRouter embedding model."""
    response = client.embeddings.create(
        model=EMBED_MODEL,
        input=text_input,
        encoding_format="float",
    )
    return response.data[0].embedding


def compute_fewshot_embeddings():
    """Precompute embeddings for all few-shot example questions."""
    return [get_embedding(ex["question"]) for ex in FEW_SHOT_EXAMPLES]


def select_dynamic_examples(query: str, fewshot_embeddings, n=2):
    """Selects the most relevant few-shot examples using embedding cosine similarity."""
    query_embedding = get_embedding(query)

    similarities = cosine_similarity([query_embedding], fewshot_embeddings)[0]
    top_indices = np.argsort(similarities)[::-1][:n]

    selected = [FEW_SHOT_EXAMPLES[i] for i in top_indices]

    examples_text = "### RELEVANT EXAMPLES\n\n"
    for ex in selected:
        examples_text += f"- Question: {ex['question']}\n  SQL: `{ex['sql']}`\n"
    return examples_text


# ==========================================
# MCP Agent Loop
# ==========================================
async def run_agent(user_query: str, system_prompt: str, status_container, messages_container):
    """
    Connects to the MCP SQL server, fetches tools, and runs an autonomous agent loop.
    """
    try:
        async with streamable_http_client(MCP_SERVER_URL) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()

                # Fetch tools from the MCP server and convert to OpenAI format
                mcp_tools_response = await session.list_tools()
                openai_tools = []

                for tool in mcp_tools_response.tools:
                    openai_tools.append({
                        "type": "function",
                        "function": {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": tool.inputSchema,
                        },
                    })

                status_container.write(f"🔌 Connected to MCP. Loaded {len(openai_tools)} tools.")

                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_query},
                ]

                # Agent loop
                max_iterations = 10
                for step in range(max_iterations):
                    status_container.write(f"🧠 Agent Thinking (Step {step + 1}/{max_iterations})...")

                    response = client.chat.completions.create(
                        model=MODEL_NAME,
                        messages=messages,
                        tools=openai_tools if openai_tools else None,
                        tool_choice="auto",
                    )

                    response_message = response.choices[0].message
                    messages.append(response_message)

                    # If no tool calls, this is the final answer
                    if not response_message.tool_calls:
                        status_container.update(label="Analysis complete!", state="complete", expanded=False)
                        messages_container.markdown(response_message.content)
                        return response_message.content

                    # Process tool calls via MCP
                    for tool_call in response_message.tool_calls:
                        tool_name = tool_call.function.name
                        tool_args = json.loads(tool_call.function.arguments)

                        if tool_name == "search_tables":
                            search_query = tool_args.get("question", "")
                            status_container.write(f"🔍 Searching for relevant tables...")
                            status_container.code(search_query, language="text")
                        elif tool_name == "execute_sql":
                            query = tool_args.get("query", "")
                            status_container.write(f"🔍 Executing SQL query...")
                            status_container.code(query, language="sql")
                        else:
                            status_container.write(f"🛠️ Calling tool: `{tool_name}`")

                        # Execute the tool via MCP
                        result = await session.call_tool(tool_name, arguments=tool_args)

                        # Extract result text
                        tool_result_text = "\n".join(
                            [c.text for c in (result.content or []) if c.type == "text"]
                        )

                        if tool_name == "search_tables":
                            status_container.write("📋 Found relevant tables.")
                        elif tool_name == "execute_sql":
                            status_container.write("✅ Query executed. Analyzing results...")

                        # Append result back to conversation
                        messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": tool_result_text,
                        })

                # If we exhaust the loop
                fallback = "I was unable to complete the analysis within the allowed steps. Please try a simpler question."
                status_container.update(label="⚠️ Reached maximum step limit.", state="error", expanded=False)
                messages_container.markdown(fallback)
                return fallback

    except Exception as e:
        import traceback
        status_container.update(label="❌ Error running agent", state="error", expanded=False)
        messages_container.error(f"Error: {e}\n\n{traceback.format_exc()}")
        return f"Error: {e}"


# --- Streamlit UI ---
st.set_page_config(page_title="AI SQL Analyst", page_icon="🕵️", layout="wide")

st.title("🕵️ AI SQL Analyst")
st.markdown(
    """
This agent can browse your database, execute queries, and answer complex questions using:
- **MCP Protocol**: Tools are served via a separate MCP server.
- **Vector Search**: It finds relevant tables using semantic similarity.
- **Dynamic Few-Shot**: It selects examples via embedding similarity.
"""
)

# Sidebar
with st.sidebar:
    st.header("Settings")
    st.info(f"Using Model: `{MODEL_NAME}`")
    st.info(f"MCP Server: `{MCP_SERVER_URL}`")

    # Initialize few-shot embeddings on first load
    if "fewshot_embeddings" not in st.session_state:
        with st.spinner("Computing few-shot embeddings..."):
            st.session_state.fewshot_embeddings = compute_fewshot_embeddings()

    if st.button("Refresh Few-Shot Embeddings"):
        st.session_state.fewshot_embeddings = compute_fewshot_embeddings()
        st.success("Few-shot embeddings updated!")

# Chat Interface
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# User Input
if prompt := st.chat_input("Ask a question about your data..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Prepare Contexts — embedding-based few-shot selection
    dynamic_examples = select_dynamic_examples(prompt, st.session_state.fewshot_embeddings)

    # System prompt — NO inline schema. The LLM must call search_tables first.
    system_prompt = f"""
You are a professional SQL Data Analyst for a PostgreSQL database. 
Your goal is to answer user questions accurately by generating and executing SQL queries.

{dynamic_examples}

WORKFLOW:
1. FIRST call `search_tables` with the user's question to discover relevant table schemas.
2. THEN use the returned schema information to write a correct SQL query.
3. Call `execute_sql` to run the query.
4. Summarize the results for the user.

BUSINESS LOGIC & SAFETY RULES:
1. **PostgreSQL Syntax**: ALWAYS use PostgreSQL-compliant SQL.
2. **Result Limit**: ALWAYS include `LIMIT 100` in your queries to prevent overwhelming the application.
3. **Soft Deletes**: Always add `WHERE is_deleted = FALSE` to any query involving the `users` table.
4. **Net Revenue Calculation**: When asked for 'Net Revenue', you MUST calculate it as `(gross_amount - refund_amount)`.
5. **Session Mapping**: To connect users and purchases/orders, always join through the `user_sessions` mapping table (instead of direct joins if applicable).

STRICT OPERATING RULES:
1. ALWAYS call `search_tables` FIRST to understand the schema before writing SQL.
2. ALWAYS use the `execute_sql` tool to get data. Never make up results.
3. ONLY use SELECT statements. 
4. If the user asks for something not possible given the schema, explain why.
5. When you receive data from the tool, provide a clear, user-friendly summary of the findings.
6. If you need to join tables, follow the Session Mapping rules above.
7. If the query returns 'no rows', let the user know explicitly.
8. Don't show raw JSON results to the user; format them nicely in your final response.

Think step-by-step about what data you need to answer the question.
"""

    # Run the async MCP agent loop
    with st.chat_message("assistant"):
        status = st.status("Solving your question...", expanded=True)
        result_container = st.container()

        final_content = asyncio.run(run_agent(prompt, system_prompt, status, result_container))

        st.session_state.messages.append(
            {"role": "assistant", "content": final_content}
        )
