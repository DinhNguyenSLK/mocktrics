def order_customers(connection):
    return connection.execute(
        """
        SELECT orders.id, customers.name
        FROM orders JOIN customers ON orders.customer_id = customers.id
        ORDER BY orders.id
        """
    ).fetchall()
