-- Conta fixa de valor variável (luz, água, cartão da loja): a baixa automática casa pela descrição, não pelo valor.
ALTER TABLE recurring_transaction ADD COLUMN variable_amount INTEGER NOT NULL DEFAULT 0;
