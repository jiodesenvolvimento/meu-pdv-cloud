import json
import logging
from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from database import engine, get_db, SyncedSale, SyncedProduct

# Configuração de logging para ver o que acontece no console
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("pdv_cloud")

app = FastAPI(title="PDV Cloud Dashboard")

class PayloadSchema(BaseModel):
    cnpj: str
    timestamp: str
    sales: List[Dict[str, Any]]
    products: List[Dict[str, Any]]

def safe_float(v):
    try:
        if v is None: return 0.0
        return float(v)
    except:
        return 0.0

def ensure_json_string(v):
    if v is None: return "[]"
    if isinstance(v, (list, dict)):
        return json.dumps(v)
    return str(v)

@app.post("/api/sync")
async def receive_sync_data(payload: PayloadSchema, db: Session = Depends(get_db)):
    cnpj = payload.cnpj
    logger.info(f"[*] Recebendo sync de CNPJ: {cnpj} - {len(payload.sales)} vendas, {len(payload.products)} produtos.")
    
    try:
        # Processa vendas
        for sale in payload.sales:
            # Verifica se já existe para evitar duplicação em re-envios
            # O PDV envia 'id', mas o dashboard busca por 'local_id' no banco
            local_id = sale.get('id')
            if local_id is None: continue

            existing = db.query(SyncedSale).filter(SyncedSale.local_id == local_id, SyncedSale.cnpj == cnpj).first()
            if not existing:
                # O PDV envia 'items', mas o código antigo buscava 'itens'
                items_data = sale.get('items') or sale.get('itens') or '[]'
                
                new_sale = SyncedSale(
                    cnpj=cnpj,
                    local_id=local_id,
                    total=safe_float(sale.get('total')),
                    date=sale.get('date'),
                    itens_json=ensure_json_string(items_data)
                )
                db.add(new_sale)
                
        # Processa produtos
        for prod in payload.products:
            code = str(prod.get('code') or "")
            if not code: continue

            existing = db.query(SyncedProduct).filter(SyncedProduct.local_code == code, SyncedProduct.cnpj == cnpj).first()
            if not existing:
                new_prod = SyncedProduct(
                    cnpj=cnpj,
                    local_code=code,
                    name=prod.get('name'),
                    price=safe_float(prod.get('price')),
                    stock=safe_float(prod.get('stock'))
                )
                db.add(new_prod)
            else:
                # Atualiza preço e estoque se já existe
                existing.price = safe_float(prod.get('price'))
                existing.stock = safe_float(prod.get('stock'))
                
        db.commit()
        return {"success": True, "message": f"Recebidas {len(payload.sales)} vendas e {len(payload.products)} produtos."}
    except Exception as e:
        db.rollback()
        logger.error(f"[!] Erro ao processar sync: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/", response_class=HTMLResponse)
async def dashboard(db: Session = Depends(get_db)):
    # Pega dados básicos para o dashboard
    total_sales = db.query(func.count(SyncedSale.id)).scalar()
    total_revenue = db.query(func.sum(SyncedSale.total)).scalar() or 0.0
    total_products = db.query(func.count(SyncedProduct.id)).scalar()
    
    # Lista as últimas 10 vendas
    recent_sales = db.query(SyncedSale).order_by(SyncedSale.id.desc()).limit(10).all()
    
    sales_html = ""
    for s in recent_sales:
        sales_html += f"<li>Venda #{s.local_id} - R$ {s.total:.2f} - {s.date} (CNPJ: {s.cnpj})</li>"
        
    html_content = f"""
    <html>
        <head>
            <title>PDV Cloud - Dashboard</title>
            <style>
                body {{ font-family: Arial, sans-serif; background: #f4f7f6; margin: 0; padding: 20px; }}
                .container {{ max-width: 800px; margin: auto; background: white; padding: 20px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); }}
                h1 {{ color: #333; }}
                .stats {{ display: flex; gap: 20px; margin-bottom: 20px; }}
                .stat-box {{ flex: 1; background: #e9ecef; padding: 15px; border-radius: 6px; text-align: center; }}
                .stat-box h3 {{ margin: 0 0 10px 0; color: #555; }}
                .stat-box p {{ margin: 0; font-size: 24px; font-weight: bold; color: #007bff; }}
                ul {{ list-style: none; padding: 0; }}
                li {{ padding: 10px; border-bottom: 1px solid #ddd; }}
            </style>
        </head>
        <body>
            <div class="container">
                <h1>☁️ Painel de Vendas na Nuvem</h1>
                <div class="stats">
                    <div class="stat-box">
                        <h3>Total Receita</h3>
                        <p>R$ {total_revenue:.2f}</p>
                    </div>
                    <div class="stat-box">
                        <h3>Vendas</h3>
                        <p>{total_sales}</p>
                    </div>
                    <div class="stat-box">
                        <h3>Produtos Sincronizados</h3>
                        <p>{total_products}</p>
                    </div>
                </div>
                
                <h2>Últimas 10 Vendas Sincronizadas</h2>
                <ul>
                    {sales_html or "<li>Nenhuma venda sincronizada ainda.</li>"}
                </ul>
                <p><small>Este é um dashboard em tempo real. Atualize a página para ver os novos dados.</small></p>
            </div>
        </body>
    </html>
    """
    return html_content

if __name__ == "__main__":
    import uvicorn
    # No local, roda na porta 8000. No Render, ele usa a porta definida pelo sistema.
    import os
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
