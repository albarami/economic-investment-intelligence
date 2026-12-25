/** Constructor-supplied deck.gl rows, before asynchronous layer setup. */
export function nightRows(layer: { readonly props: unknown }): {
  cell: string;
  factId: string;
  classId: string;
}[] {
  const supplied = layer.props as Record<
    symbol,
    { data: { cell: string; factId: string; classId: string }[] }
  >;
  return (
    supplied[Symbol.for('asyncPropOriginal')]?.data ??
    supplied[Symbol.for('asyncPropResolved')]!.data
  );
}
