def find_user_ids(connection, name):
    rows = connection.execute("SELECT id FROM users WHERE name = ? ORDER BY id", (name,))
    return [user_id for (user_id,) in rows]
