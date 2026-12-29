import { useId, useState } from 'react';
import { text, type Language } from '../i18n';

const ARABIC_DIGITS = /[\u0660-\u0669\u06f0-\u06f9]/g;

function westernDigits(value: string) {
  return value.replace(ARABIC_DIGITS, (digit) =>
    String(digit.charCodeAt(0) & 0xf),
  );
}

export type AddressTriple = readonly [string, string, string];

/**
 * Zone, street and building as the three digit strings that were typed. Only
 * here Arabic digits become Western ones; a zero in front stays, and a text
 * of any other form gives nothing to send.
 */
export function addressTriple(typed: string): AddressTriple | null {
  const parts = westernDigits(typed).trim().split(/\s+/u);
  if (parts.length !== 3 || !parts.every((part) => /^[0-9]{1,7}$/.test(part)))
    return null;
  return [parts[0]!, parts[1]!, parts[2]!];
}

const labels = [
  'field.address.zone',
  'field.address.street',
  'field.address.building',
] as const;

export function AddressFields({
  language,
  busy,
  onEdit,
  onFind,
}: {
  language: Language;
  busy: boolean;
  onEdit: () => void;
  onFind: (triple: AddressTriple) => void;
}) {
  const id = useId();
  const [values, setValues] = useState<AddressTriple>(['', '', '']);
  const [missing, setMissing] = useState(-1);
  function edit(next: AddressTriple) {
    onEdit();
    setMissing(-1);
    setValues(next);
  }

  return (
    <form
      className="address-fields"
      role="search"
      aria-label={text(language, 'field.label.address')}
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        const blank = values.indexOf('');
        if (blank !== -1) {
          setMissing(blank);
          event.currentTarget.querySelectorAll('input')[blank]?.focus();
          return;
        }
        onFind(values);
      }}
    >
      <div className="address-numbers">
        {labels.map((label, i) => (
          <label key={label}>
            {text(language, label)}
            <input
              type="text"
              dir="ltr"
              inputMode="numeric"
              autoComplete="off"
              maxLength={7}
              autoFocus={i === 0}
              required
              aria-invalid={i === missing || undefined}
              aria-describedby={i === missing ? id : undefined}
              value={values[i]}
              onPaste={(event) => {
                const pasted = event.clipboardData.getData('text');
                const triple = i === 0 && addressTriple(pasted);
                if (triple) {
                  event.preventDefault();
                  edit(triple);
                } else if (!/^[0-9]{1,7}$/.test(westernDigits(pasted)))
                  event.preventDefault();
              }}
              onChange={(event) => {
                const next = westernDigits(event.currentTarget.value);
                if (!/^[0-9]{0,7}$/.test(next)) return;
                const parts: [string, string, string] = [...values];
                parts[i] = next;
                edit(parts);
              }}
            />
          </label>
        ))}
      </div>
      {missing !== -1 && (
        <p id={id} role="alert">
          {text(language, 'field.hint.address')}
        </p>
      )}
      <button type="submit" disabled={busy}>
        {text(language, 'draw.find')}
      </button>
    </form>
  );
}
