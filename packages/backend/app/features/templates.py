from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.sandbox.filesystem import WorkspaceFilesystem

TEMPLATES: list[dict] = [
    {
        "id": "nextjs-app",
        "name": "Next.js App",
        "description": "Next.js 14 app with TypeScript, Tailwind CSS and a ready-to-use API route.",
        "tags": ["react", "typescript", "fullstack"],
        "icon": "⚡",
        "files": {
            "package.json": '{\n  "name": "my-next-app",\n  "version": "0.1.0",\n  "scripts": {\n    "dev": "next dev",\n    "build": "next build",\n    "start": "next start"\n  },\n  "dependencies": {\n    "next": "14.2.3",\n    "react": "^18",\n    "react-dom": "^18"\n  },\n  "devDependencies": {\n    "typescript": "^5",\n    "@types/node": "^20",\n    "@types/react": "^18",\n    "tailwindcss": "^3",\n    "autoprefixer": "^10",\n    "postcss": "^8"\n  }\n}\n',
            "app/page.tsx": '"use client"\n\nexport default function Home() {\n  return (\n    <main className="flex min-h-screen flex-col items-center justify-center p-24">\n      <h1 className="text-4xl font-bold">Hello from AgentDesk 🚀</h1>\n    </main>\n  )\n}\n',
            "app/layout.tsx": 'import type { Metadata } from "next"\nimport "./globals.css"\n\nexport const metadata: Metadata = { title: "My App" }\n\nexport default function RootLayout({ children }: { children: React.ReactNode }) {\n  return (\n    <html lang="en">\n      <body>{children}</body>\n    </html>\n  )\n}\n',
            "app/globals.css": "@tailwind base;\n@tailwind components;\n@tailwind utilities;\n",
            "app/api/hello/route.ts": 'import { NextResponse } from "next/server"\n\nexport async function GET() {\n  return NextResponse.json({ message: "Hello from AgentDesk!" })\n}\n',
            "README.md": "# My Next.js App\n\nGenerated with AgentDesk template.\n\n```bash\nnpm install\nnpm run dev\n```\n",
        },
    },
    {
        "id": "fastapi-sqlite",
        "name": "FastAPI + SQLite",
        "description": "Python REST API with FastAPI, SQLAlchemy and SQLite. Includes CRUD endpoints.",
        "tags": ["python", "api", "backend"],
        "icon": "🐍",
        "files": {
            "requirements.txt": "fastapi\nuvicorn[standard]\nsqlalchemy\n",
            "main.py": 'from fastapi import FastAPI, HTTPException\nfrom sqlalchemy import create_engine, Column, Integer, String\nfrom sqlalchemy.orm import DeclarativeBase, Session\nfrom pydantic import BaseModel\n\napp = FastAPI(title="AgentDesk API")\nengine = create_engine("sqlite:///./app.db")\n\nclass Base(DeclarativeBase):\n    pass\n\nclass Item(Base):\n    __tablename__ = "items"\n    id = Column(Integer, primary_key=True, index=True)\n    name = Column(String, nullable=False)\n    description = Column(String, default="")\n\nBase.metadata.create_all(bind=engine)\n\nclass ItemCreate(BaseModel):\n    name: str\n    description: str = ""\n\n@app.get("/items")\ndef list_items():\n    with Session(engine) as db:\n        return db.query(Item).all()\n\n@app.post("/items")\ndef create_item(payload: ItemCreate):\n    with Session(engine) as db:\n        item = Item(**payload.model_dump())\n        db.add(item)\n        db.commit()\n        db.refresh(item)\n        return item\n\n@app.get("/items/{item_id}")\ndef get_item(item_id: int):\n    with Session(engine) as db:\n        item = db.get(Item, item_id)\n        if not item:\n            raise HTTPException(404, "Not found")\n        return item\n',
            "README.md": "# FastAPI + SQLite\n\nGenerated with AgentDesk template.\n\n```bash\npip install -r requirements.txt\nuvicorn main:app --reload\n```\n\nDocs: http://localhost:8000/docs\n",
        },
    },
    {
        "id": "python-cli",
        "name": "Python CLI",
        "description": "Command-line tool with Click, rich output and argument parsing.",
        "tags": ["python", "cli", "tool"],
        "icon": "🔧",
        "files": {
            "requirements.txt": "click\nrich\n",
            "cli.py": 'import click\nfrom rich.console import Console\nfrom rich.table import Table\n\nconsole = Console()\n\n@click.group()\ndef cli():\n    """My AgentDesk CLI tool."""\n    pass\n\n@cli.command()\n@click.argument("name")\n@click.option("--count", default=1, help="Number of greetings")\ndef greet(name: str, count: int):\n    """Greet someone."""\n    for _ in range(count):\n        console.print(f"[bold green]Hello, {name}![/bold green]")\n\n@cli.command()\ndef info():\n    """Show system info."""\n    table = Table(title="System Info")\n    table.add_column("Key")\n    table.add_column("Value")\n    import platform\n    table.add_row("Python", platform.python_version())\n    table.add_row("OS", platform.system())\n    console.print(table)\n\nif __name__ == "__main__":\n    cli()\n',
            "README.md": "# Python CLI\n\nGenerated with AgentDesk template.\n\n```bash\npip install -r requirements.txt\npython cli.py greet World\npython cli.py info\n```\n",
        },
    },
    {
        "id": "express-api",
        "name": "Express API",
        "description": "Node.js REST API with Express, CORS and in-memory store.",
        "tags": ["node", "api", "javascript"],
        "icon": "🟢",
        "files": {
            "package.json": '{\n  "name": "express-api",\n  "version": "1.0.0",\n  "scripts": {\n    "start": "node index.js",\n    "dev": "node --watch index.js"\n  },\n  "dependencies": {\n    "express": "^4.19.2",\n    "cors": "^2.8.5"\n  }\n}\n',
            "index.js": 'const express = require("express")\nconst cors = require("cors")\n\nconst app = express()\napp.use(cors())\napp.use(express.json())\n\nconst items = []\nlet nextId = 1\n\napp.get("/items", (req, res) => res.json(items))\n\napp.post("/items", (req, res) => {\n  const item = { id: nextId++, ...req.body, createdAt: new Date() }\n  items.push(item)\n  res.status(201).json(item)\n})\n\napp.delete("/items/:id", (req, res) => {\n  const idx = items.findIndex(i => i.id === +req.params.id)\n  if (idx === -1) return res.status(404).json({ error: "Not found" })\n  items.splice(idx, 1)\n  res.status(204).end()\n})\n\nconst PORT = process.env.PORT || 3000\napp.listen(PORT, () => console.log(`Server running on http://localhost:${PORT}`))\n',
            "README.md": "# Express API\n\nGenerated with AgentDesk template.\n\n```bash\nnpm install\nnpm run dev\n```\n",
        },
    },
    {
        "id": "stripe-checkout",
        "name": "Stripe Checkout",
        "description": "Full Stripe payment flow with webhook handling and AgentDesk mock support.",
        "tags": ["stripe", "payments", "node"],
        "icon": "💳",
        "files": {
            "package.json": '{\n  "name": "stripe-checkout",\n  "version": "1.0.0",\n  "scripts": { "start": "node server.js", "dev": "node --watch server.js" },\n  "dependencies": { "express": "^4.19.2", "stripe": "^14.0.0", "cors": "^2.8.5" }\n}\n',
            "server.js": 'const express = require("express")\nconst Stripe = require("stripe")\nconst cors = require("cors")\n\nconst app = express()\nconst stripe = Stripe(process.env.STRIPE_SECRET_KEY || "sk_test_agentdesk_mock")\n\napp.use(cors())\napp.use(express.json())\n\napp.post("/create-payment-intent", async (req, res) => {\n  try {\n    const { amount, currency = "usd" } = req.body\n    const paymentIntent = await stripe.paymentIntents.create({ amount, currency })\n    res.json({ clientSecret: paymentIntent.client_secret })\n  } catch (err) {\n    res.status(400).json({ error: err.message })\n  }\n})\n\napp.post("/webhook", express.raw({ type: "application/json" }), (req, res) => {\n  const event = req.body\n  console.log("Webhook received:", event.type)\n  res.json({ received: true })\n})\n\napp.listen(3000, () => console.log("Stripe server on http://localhost:3000"))\n',
            "README.md": "# Stripe Checkout\n\nGenerated with AgentDesk template. AgentDesk mocking intercepts Stripe API calls automatically.\n\n```bash\nnpm install\nnpm run dev\n```\n",
        },
    },
]

_TEMPLATE_MAP = {t["id"]: t for t in TEMPLATES}


async def apply_template(template_id: str, filesystem: "WorkspaceFilesystem") -> list[str]:
    template = _TEMPLATE_MAP[template_id]
    written: list[str] = []
    for rel_path, content in template["files"].items():
        virtual_path = f"/workspace/{rel_path}"
        await filesystem.write_text(virtual_path, content)
        written.append(virtual_path)
    return written
