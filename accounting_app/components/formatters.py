"""
Formatting helpers — INR currency, date formatting, number-to-words.
"""


def fmt_inr(n: float) -> str:
    """Format number as Indian Rupees: ₹ 12,34,567.00"""
    if n is None or n == 0:
        return "0.00"
    abs_n = abs(n)
    # Indian number system: last 3 digits, then groups of 2
    s = f"{abs_n:,.2f}"
    # Convert international format to Indian format
    parts = s.split(".")
    integer_part = parts[0].replace(",", "")
    decimal_part = parts[1]

    if len(integer_part) <= 3:
        formatted = integer_part
    else:
        last_three = integer_part[-3:]
        remaining = integer_part[:-3]
        # Group remaining in pairs from right
        groups = []
        while remaining:
            groups.insert(0, remaining[-2:])
            remaining = remaining[:-2]
        formatted = ",".join(groups) + "," + last_three

    result = formatted + "." + decimal_part
    return f"-{result}" if n < 0 else result


def num_to_words(num: float) -> str:
    """Convert number to Indian English words: 'Rupees Twelve Lakh Thirty Four Thousand Only'"""
    if not num or num == 0:
        return "Rupees Zero Only"

    n = abs(int(round(num)))
    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight",
            "Nine", "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen",
            "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy",
            "Eighty", "Ninety"]

    def two_digit(x):
        if x < 20:
            return ones[x]
        return tens[x // 10] + (" " + ones[x % 10] if x % 10 else "")

    if n == 0:
        return "Zero"

    crore = n // 10000000
    lakh = (n % 10000000) // 100000
    thousand = (n % 100000) // 1000
    hundred = (n % 1000) // 100
    remainder = n % 100

    parts = []
    if crore:
        parts.append(two_digit(crore) + " Crore")
    if lakh:
        parts.append(two_digit(lakh) + " Lakh")
    if thousand:
        parts.append(two_digit(thousand) + " Thousand")
    if hundred:
        parts.append(ones[hundred] + " Hundred")
    if remainder:
        if parts:
            parts.append("and " + two_digit(remainder))
        else:
            parts.append(two_digit(remainder))

    return "Rupees " + " ".join(parts).strip() + " Only"
