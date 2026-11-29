IF OBJECT_ID('dbo.shopping_list_entries', 'U') IS NULL
BEGIN
    CREATE TABLE dbo.shopping_list_entries (
        id INT IDENTITY(1,1) NOT NULL PRIMARY KEY,
        client_id UNIQUEIDENTIFIER NOT NULL,
        recipe_id INT NOT NULL,
        target_servings INT NOT NULL,
        created_at DATETIME2 NOT NULL
            CONSTRAINT DF_shopping_list_entries_created_at
            DEFAULT SYSUTCDATETIME(),
        updated_at DATETIME2 NOT NULL
            CONSTRAINT DF_shopping_list_entries_updated_at
            DEFAULT SYSUTCDATETIME(),
        CONSTRAINT CK_shopping_list_entries_recipe_id_positive
            CHECK (recipe_id > 0),
        CONSTRAINT CK_shopping_list_entries_target_servings_positive
            CHECK (target_servings > 0),
        CONSTRAINT UQ_shopping_list_entries_client_recipe
            UNIQUE (client_id, recipe_id)
    );
END;
