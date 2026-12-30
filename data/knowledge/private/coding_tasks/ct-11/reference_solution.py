def count_segments(values, target):
    frequencies = {0: 1}
    prefix = count = 0
    for value in values:
        prefix += value
        count += frequencies.get(prefix - target, 0)
        frequencies[prefix] = frequencies.get(prefix, 0) + 1
    return count
