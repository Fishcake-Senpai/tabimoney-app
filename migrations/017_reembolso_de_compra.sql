-- Reembolso ligado à compra: a entrada abate o gasto da compra em vez de contar como receita.
-- Uma compra pode ter vários reembolsos (cada amigo paga a sua parte) e um reembolso pode cobrir várias compras.
-- Quanto cada ligação abate é calculado na leitura (app/services/refunds.py), então valor corrigido não deixa resto.
CREATE TABLE IF NOT EXISTS transaction_refund (
    id INTEGER PRIMARY KEY,
    refund_id INTEGER NOT NULL REFERENCES cash_transaction(id),
    purchase_id INTEGER NOT NULL REFERENCES cash_transaction(id),
    author TEXT NOT NULL DEFAULT 'usuario',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (refund_id, purchase_id)
);

CREATE INDEX IF NOT EXISTS idx_transaction_refund_purchase ON transaction_refund (purchase_id);
