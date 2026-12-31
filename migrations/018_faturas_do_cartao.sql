-- Faturas do cartão, para a tela Próximos dias: a origem manda as fechadas (GET /bills da Pluggy).
CREATE TABLE IF NOT EXISTS card_bill (
    id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES financial_account(id) ON DELETE CASCADE,
    external_id TEXT NOT NULL,
    due_date TEXT NOT NULL,
    close_date TEXT,
    amount_cents INTEGER NOT NULL,
    UNIQUE(account_id, external_id)
);
-- Vencimento informado pelo banco (creditData) e os dias que o usuário acertou à mão, que valem mais.
ALTER TABLE financial_account ADD COLUMN card_due_date TEXT;
ALTER TABLE financial_account ADD COLUMN bill_due_day INTEGER CHECK (bill_due_day BETWEEN 1 AND 31);
ALTER TABLE financial_account ADD COLUMN bill_close_day INTEGER CHECK (bill_close_day BETWEEN 1 AND 31);
