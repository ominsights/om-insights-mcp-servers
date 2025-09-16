# clients/my_client.py
import asyncio, json
from pprint import pprint
from fastmcp import Client

def to_dict(obj):
    # works for pydantic v2, v1, or plain objects
    for meth in ("model_dump", "dict"):
        if hasattr(obj, meth):
            try:
                return getattr(obj, meth)()
            except Exception:
                pass
    try:
        return vars(obj)
    except Exception:
        return str(obj)

async def main():
    client = Client("http://localhost:8002/mcp")
    async with client:
        tools = await client.list_tools()

        print("\nTool names:", [t.name for t in tools], "\n")

        for t in tools:
            print("=" * 80)
            print("NAME:", getattr(t, "name", None))
            print("DESCRIPTION:", getattr(t, "description", None))

            # Dump the whole object (often includes summary, tags, etc.)
            print("\nFULL OBJECT:")
            pprint(to_dict(t))

            # Try to dump input/output JSON Schemas if exposed
            # (different fastmcp versions use different attribute names)
            for label, attr_candidates in [
                ("INPUT SCHEMA", ("input_schema", "input_model_schema", "request_schema")),
                ("OUTPUT SCHEMA", ("output_schema", "output_model_schema", "response_schema")),
            ]:
                schema = None
                for attr in attr_candidates:
                    if hasattr(t, attr):
                        schema = getattr(t, attr)
                        break
                if schema is not None:
                    print(f"\n{label}:")
                    try:
                        # handle dicts or pydantic models
                        if hasattr(schema, "model_json_schema"):
                            schema = schema.model_json_schema()
                        elif hasattr(schema, "model_dump"):
                            schema = schema.model_dump()
                        print(json.dumps(schema, indent=2, default=str))
                    except Exception:
                        pprint(schema)

        # OPTIONAL: write to a file for offline inspection
        with open("tools_dump.json", "w", encoding="utf-8") as f:
            json.dump([to_dict(t) for t in tools], f, indent=2, default=str)
            print("\nWrote tools_dump.json")

asyncio.run(main())
