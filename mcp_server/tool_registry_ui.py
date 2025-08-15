# tool_registry_ui.py

from fastapi.responses import HTMLResponse
from fastapi import Request

def tool_registry_html(request: Request):
    app = request.app  # Get FastAPI app from request
    rows = []
    for route in app.routes:
        # Only document routes with tags, skip docs/static/internal
        if hasattr(route, "tags") and route.tags and not route.path.startswith("/docs"):
            summary = getattr(route, "summary", "")
            description = getattr(route, "description", "")
            tags = ", ".join(route.tags)
            # Get allowed HTTP methods except HEAD/OPTIONS
            methods = [m for m in route.methods if m not in ("HEAD", "OPTIONS")]
            rows.append(f"""
                <tr>
                    <td><code>{route.path}</code></td>
                    <td>{', '.join(methods)}</td>
                    <td>{tags}</td>
                    <td>{summary}</td>
                    <td>{description}</td>
                </tr>
            """)

    html = f"""
    <html>
    <head>
        <title>Tool Registry</title>
        <style>
            body {{ font-family: Arial, sans-serif; padding: 2rem; background: #fafbfc; }}
            h2 {{ color: #333; }}
            table {{ border-collapse: collapse; width: 100%; background: #fff; box-shadow: 0 2px 8px #eee; }}
            th, td {{ border: 1px solid #eee; padding: 0.75rem 1rem; text-align: left; }}
            th {{ background: #f5f6fa; color: #222; font-weight: 600; }}
            tr:nth-child(even) {{ background: #f7f8fa; }}
            code {{ background: #f0f0f5; padding: 2px 5px; border-radius: 4px; }}
        </style>
    </head>
    <body>
        <h2>OmniInsights Tool Registry</h2>
        <p>This is a custom registry showing all available tools (API endpoints) and their tags. Click endpoints to try them in Swagger.</p>
        <table>
            <thead>
                <tr>
                    <th>Endpoint</th>
                    <th>Method(s)</th>
                    <th>Tags</th>
                    <th>Summary</th>
                    <th>Description</th>
                </tr>
            </thead>
            <tbody>
                {''.join(rows)}
            </tbody>
        </table>
        <br>
        <a href="/docs" target="_blank">Open Swagger UI</a>
    </body>
    </html>
    """
    return HTMLResponse(content=html)
