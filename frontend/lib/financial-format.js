export function formatFinancialNumber(
  value,
  { currency, compact = true, maximumFractionDigits = 2 } = {},
) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const options = {
    maximumFractionDigits,
    ...(compact ? { notation: "compact" } : {}),
  };
  if (currency) {
    try {
      return new Intl.NumberFormat("en-US", {
        ...options,
        style: "currency",
        currency,
        currencyDisplay: "code",
      }).format(Number(value));
    } catch {
      return `${new Intl.NumberFormat("en-US", options).format(Number(value))} ${currency}`;
    }
  }
  return new Intl.NumberFormat("en-US", options).format(Number(value));
}

export function reportedFinancialValue(record) {
  const value = record?.reported_value;
  return value == null || value === "" ? "—" : String(value);
}
