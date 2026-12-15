/** Closed refusal words must have a string in both application catalogues. */
export function catalogueParity(en, ar) {
  const present = (value) => typeof value === 'string' && value.trim() !== '';
  return [...new Set([...Object.keys(en), ...Object.keys(ar)])].filter(
    (key) => !present(en[key]) || !present(ar[key]),
  );
}
