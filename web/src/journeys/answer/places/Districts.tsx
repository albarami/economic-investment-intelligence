import { useMemo, useState, useId } from 'react';
import type {
  District,
  loadDistrictCompare,
  PlaceKind,
} from '../../../api/place-reads';
import { FactChip } from '../../../facts/FactChip';
import { text, type Language } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { Search } from './DistrictChoices';
import { Edition, Limits, NumberOf } from './Figures';
import { changeKind } from './Kind';
import { Announce, Directory, Mark, useLinks, type Display } from './Rows';

type CompareProps = AnswerPartProps & {
  data: Awaited<ReturnType<typeof loadDistrictCompare>>;
  kind?: PlaceKind;
  residents: boolean;
};

function Switch({ asked, language, onAsk, residents, kind }: CompareProps) {
  return (
    <div
      className="places-switch"
      role="group"
      aria-label={text(language, 'places.switch')}
    >
      <button
        type="button"
        aria-pressed={!residents}
        onClick={() => {
          if (residents) onAsk({ ...asked, key: 'districts_listed' });
        }}
      >
        {text(language, kind ? `places.kind.${kind}` : 'places.entries')}
      </button>
      <button
        type="button"
        aria-pressed={residents}
        onClick={() => {
          if (!residents) onAsk({ ...asked, key: 'districts_residents' });
        }}
      >
        {text(language, 'places.residents')}
      </button>
    </div>
  );
}

function DistrictName({
  district,
  language,
}: {
  district: District;
  language: Language;
}) {
  const en = (
    <bdi dir="ltr" lang="en">
      {district.nameEn}
    </bdi>
  );
  const ar = (
    <bdi dir="rtl" lang="ar">
      {district.nameAr}
    </bdi>
  );
  return (
    <span>
      {language === 'ar' ? ar : en}
      {language === 'ar' ? en : ar}
    </span>
  );
}

function Census({
  district,
  display,
}: {
  district: District;
  display: Display;
}) {
  const { language, onOpen } = display;
  if (!district.residents) return <p>{text(language, 'places.missing')}</p>;
  const { id, year, bar } = district.residents;
  return (
    <>
      <div>
        {text(language, 'places.census')}{' '}
        <FactChip
          variant="reference"
          language={language}
          kind="calendar_year"
          value={year}
          recordId={id}
          factId={id}
          onOpen={onOpen}
        />
      </div>
      <NumberOf id={id} display={display} />
      <progress aria-hidden="true" max={1000} value={bar} dir="ltr" />
    </>
  );
}

function Actions({ props, index }: { props: CompareProps; index: number }) {
  const { language, asked, onAsk, data } = props;
  const [replace, setReplace] = useState(false);
  const district = data.districts[index]!;
  const keys = asked.districts!;
  const name = language === 'ar' ? district.nameAr : district.nameEn;
  function swap() {
    const districts = keys.slice();
    districts[index] = keys[index + 1]!;
    districts[index + 1] = district.key;
    onAsk({ ...asked, districts });
  }
  const remove = () =>
    onAsk({ ...asked, districts: keys.filter((key) => key !== district.key) });
  return (
    <div className="places-actions">
      {index + 1 < keys.length && (
        <button type="button" onClick={swap}>
          {text(language, 'places.swap')}
          <span className="visually-hidden">{name}</span>
        </button>
      )}
      <button
        type="button"
        aria-expanded={replace}
        onClick={() => setReplace(!replace)}
      >
        {text(language, 'places.replace')}
        <span className="visually-hidden">{name}</span>
      </button>
      <button type="button" onClick={remove}>
        {text(language, 'places.remove')}
        <span className="visually-hidden">{name}</span>
      </button>
      {replace && (
        <Search
          {...props}
          replace={district.key}
          onCancel={() => setReplace(false)}
        />
      )}
    </div>
  );
}

function Column({
  props,
  district,
  index,
  links,
  display,
}: {
  props: CompareProps;
  district: District;
  index: number;
  links: ReturnType<typeof useLinks>;
  display: Display;
}) {
  const title = useId();
  const { kind, language, residents } = props;
  return (
    <section data-district={district.key} aria-labelledby={title}>
      <h3 id={title}>
        <Mark language={language} index={index} />
        <DistrictName {...{ district, language }} />
      </h3>
      {residents && <Census {...{ district, display }} />}
      {kind &&
        (district.listed ? (
          <div data-context={residents || undefined}>
            {residents && <small>{text(language, 'places.context')}</small>}
            <NumberOf id={district.listed.id} display={display} kind={kind} />
            <Edition count={district.listed} display={display} />
            {!residents && (
              <>
                <progress
                  aria-hidden="true"
                  max={1000}
                  value={district.listed.bar}
                  dir="ltr"
                />
                <Directory places={district.places} {...{ links, display }} />
              </>
            )}
          </div>
        ) : (
          <p>{text(language, 'places.absent')}</p>
        ))}
      <Actions {...{ props, index }} />
    </section>
  );
}

export function Districts(props: CompareProps) {
  const { language, data, onOpen, residents, kind } = props;
  const [add, setAdd] = useState(false);
  const display = {
    language,
    registry: data.registry,
    onOpen: (id: string) => onOpen(id, data.registry),
  };
  const keys = useMemo(() => data.districts.map((d) => d.key), [data]);
  const places = useMemo(
    () => (residents ? [] : data.districts.flatMap((d) => d.places)),
    [data, residents],
  );
  const links = useLinks(props, places, keys, data.sources);
  return (
    <>
      <Switch {...props} />
      {!residents && <Announce links={links} language={language} />}
      <div className="places-columns">
        {data.districts.map((district, index) => (
          <Column
            key={district.key}
            {...{ props, district, index, links, display }}
          />
        ))}
      </div>
      <div className="places-actions">
        {keys.length < 4 &&
          (add ? (
            <Search {...props} onCancel={() => setAdd(false)} />
          ) : (
            <button type="button" onClick={() => setAdd(true)}>
              {text(language, 'places.add')}
            </button>
          ))}
        {kind && !residents && (
          <button type="button" onClick={() => changeKind(props)}>
            {text(language, 'places.change')}
          </button>
        )}
      </div>
      <Limits
        language={language}
        mode={residents ? 'residents' : 'listed'}
        directory={!!kind}
      />
    </>
  );
}
