def balance_index(values):
    left = 0
    right = sum(values)
    for index, value in enumerate(values):
        right -= value
        if left == right:
            return index
        left += value
    return -1
