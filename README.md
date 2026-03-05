# Workshop 6 - SQL Query Agent (Mockup DB)

This workshop demonstrates a simple SQL query agent that converts natural language to SQL and executes it against a mockup E-commerce database (Users, Products, Orders).

## How to Run

1. **Set your API Key**:
   Create a `.env` file in this directory and add your OpenRouter API key:
   ```env
   OPENROUTER_API_KEY=your_api_key_here
   ```

2. **Start the services**:
   ```bash
   docker compose up -d --build
   ```
3. **Test the MCP Server**:
   Use MCP Inspector to check [http://localhost:8000](http://localhost:8000).

4. **Access the Agent**:
   Open your browser and go to [http://localhost:8501](http://localhost:8501).

## Services
- `postgresql`: The database engine, initialized with `init.sql`.
- `sql-agent`: Streamlit application that handles natural language interaction.

## Features
- Direct SQL generation via LLM (No complex tool frameworks).
- Dynamic schema introspection.
- Query history visualization.
