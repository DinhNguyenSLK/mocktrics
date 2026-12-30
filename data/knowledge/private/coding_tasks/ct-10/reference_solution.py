def longest_distinct(text):
    last = {}
    start = best = 0
    for index, char in enumerate(text):
        start = max(start, last.get(char, -1) + 1)
        last[char] = index
        best = max(best, index - start + 1)
    return best
