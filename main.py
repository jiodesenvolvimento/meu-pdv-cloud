import os
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from typing import List, Dict, Any
import json
from datetime import datetime

from database import engine, Base, get_db
from models import Client, CloudSale, CloudProduct

# Cria as tabelas se não existirem (ideal para testes locais com SQLite)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="PDV Cloud API")

# Verifica autenticação via Header X-API-Key ou CNPJ simples
def verify_api_key(x_api_key: str = Header(None), cnpj: str = Header(None), db: Session = Depends(get_db)):
    # Em produção, você verificaria o x_api_key real. 
    # Por enquanto, apenas aceitamos se um CNPJ for fornecido
    if not cnpj:
         raise HTTPException(status_code=401, detail="CNPJ Header missing")
    return cnpj

@app.post("/api/sync")
def sync_data(request_data: Dict[Any, Any], db: Session = Depends(get_db)):
    cnpj = request_data.get("cnpj")
    if cnpj:
        import re
        cnpj = re.sub(r'\D', '', cnpj)
    if not cnpj or cnpj == "UNKNOWN":
        return {"success": False, "error": "CNPJ não informado ou inválido"}
        
    sales_data = request_data.get("sales", [])
    products_data = request_data.get("products", [])
    
    # Processa Vendas
    for s in sales_data:
        # Checa se já existe
        existing = db.query(CloudSale).filter(CloudSale.cnpj == cnpj, CloudSale.local_id == s.get("id")).first()
        if existing:
            # Atualiza
            existing.canceled = s.get("canceled", False)
            existing.total = s.get("total", existing.total)
            existing.synced_at = datetime.now()
        else:
            # Insere
            new_sale = CloudSale(
                cnpj=cnpj,
                local_id=s.get("id"),
                date=s.get("date"),
                items=s.get("items"),
                subtotal=s.get("subtotal"),
                discount=s.get("discount"),
                total=s.get("total"),
                paymentMethod=s.get("paymentMethod"),
                amountReceived=s.get("amountReceived"),
                change=s.get("change"),
                canceled=s.get("canceled", False),
                cashId=s.get("cashId"),
                payments=s.get("payments"),
                operador=s.get("operador")
            )
            db.add(new_sale)
            
    # Processa Produtos
    for p in products_data:
        existing = db.query(CloudProduct).filter(CloudProduct.cnpj == cnpj, CloudProduct.code == p.get("code")).first()
        if existing:
            existing.name = p.get("name")
            existing.price = p.get("price")
            existing.stock = p.get("stock")
            existing.synced_at = datetime.now()
        else:
            new_prod = CloudProduct(
                cnpj=cnpj,
                code=p.get("code"),
                name=p.get("name"),
                price=p.get("price"),
                purchase=p.get("purchase"),
                stock=p.get("stock"),
                minStock=p.get("minStock"),
                category=p.get("category"),
                brand=p.get("brand")
            )
            db.add(new_prod)
            
    db.commit()
    
    return {"success": True, "message": f"Sincronizados {len(sales_data)} vendas e {len(products_data)} produtos."}

@app.get("/api/dashboard/{cnpj}")
def get_dashboard_data(cnpj: str, db: Session = Depends(get_db)):
    """Retorna dados resumidos para o Dashboard web."""
    import re
    cnpj = re.sub(r'\D', '', cnpj)
    
    # Vendas não canceladas
    sales = db.query(CloudSale).filter(CloudSale.cnpj == cnpj, CloudSale.canceled == False).all()
    
    from datetime import datetime
    hoje_str = datetime.now().strftime("%d/%m/%Y")
    
    vendas_hoje = [s for s in sales if s.date and s.date.startswith(hoje_str)]
    
    total_faturado = sum([s.total or 0 for s in sales])
    total_vendas = len(sales)
    
    hoje_faturado = sum([s.total or 0 for s in vendas_hoje])
    hoje_qtd = len(vendas_hoje)
    
    return {
        "success": True,
        "cnpj": cnpj,
        "hoje_faturado": hoje_faturado,
        "hoje_vendas": hoje_qtd,
        "total_faturado": total_faturado,
        "total_vendas": total_vendas,
        "data_hoje": hoje_str
    }

# Servir página HTML simples
@app.get("/", response_class=HTMLResponse)
def get_dashboard_html():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Retaguarda Nuvem PDV</title>
        <style>
            body { font-family: Arial; background: #f4f4f9; padding: 20px; }
            .card { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); display: inline-block; margin: 10px; width: 250px; text-align: center; }
            h1 { color: #333; }
            .value { font-size: 24px; font-weight: bold; color: #2563eb; }
        </style>
    </head>
    <body>
        <h1>📊 Retaguarda em Nuvem</h1>
        <div>
            <input type="text" id="cnpjInput" placeholder="Digite seu CNPJ..." />
            <button onclick="carregar()">Buscar Dados</button>
        </div>
        <br>
        <div id="results" style="display:none;">
            <div class="card" style="border: 2px solid #2563eb;">
                <h3>Vendas Hoje</h3>
                <div class="value" id="hojeQtd">0</div>
                <div class="value" style="color: #10b981; margin-top: 10px;" id="hojeFaturado">R$ 0,00</div>
            </div>
            <div class="card">
                <h3>Total Geral (Mês/Ano)</h3>
                <div class="value" id="qtdVendas" style="font-size: 18px; color: #666;">0</div>
                <div class="value" id="valFaturado" style="font-size: 18px; color: #666;">R$ 0,00</div>
            </div>
        </div>
        
        <script>
            async function carregar() {
                const cnpj = document.getElementById('cnpjInput').value;
                if(!cnpj) return;
                
                const res = await fetch('/api/dashboard/' + cnpj);
                const data = await res.json();
                
                if(data.success) {
                    document.getElementById('results').style.display = 'block';
                    
                    document.getElementById('hojeQtd').innerText = data.hoje_vendas + ' vendas';
                    document.getElementById('hojeFaturado').innerText = 'R$ ' + data.hoje_faturado.toFixed(2).replace('.', ',');
                    
                    document.getElementById('qtdVendas').innerText = data.total_vendas + ' vendas';
                    document.getElementById('valFaturado').innerText = 'R$ ' + data.total_faturado.toFixed(2).replace('.', ',');
                }
            }
        </script>
    </body>
    </html>
    """
