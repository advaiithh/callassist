import { type JSX } from 'react';
import { useTranslation } from 'react-i18next';

import type { DraftDocument, LocalComplaint } from '../lib/conversation';
import { channelHref, displayNumber } from '../lib/sendLinks';

const BUTTON =
  'flex min-h-14 items-center justify-center gap-2 rounded-xl px-5 text-lg font-semibold';

interface SendNowProps {
  local: LocalComplaint;
  document: DraftDocument;
  /** Saves the case so the complaint is tracked; hidden once saved. */
  onSent?: () => void;
}

/**
 * One-tap sending for a local complaint ("no water since morning"): the office
 * the server found, and a button per channel that opens the phone's dialler,
 * WhatsApp, SMS or email with the complaint already filled in. The citizen
 * presses send: the app never files for them.
 */
export function SendNow({ local, document, onSent }: SendNowProps): JSX.Element {
  const { t } = useTranslation();
  const office = local.office;
  const subject = document.subject || document.title;
  const message = document.english_full;

  const copyThenOpen = (url: string): void => {
    try {
      void navigator.clipboard.writeText(message).catch(() => undefined);
    } catch {
      // No clipboard (plain HTTP or an old browser): the website still opens.
    }
    window.open(url, '_blank', 'noopener');
  };

  const share = async (): Promise<void> => {
    if (typeof navigator.share === 'function') {
      try {
        await navigator.share({ title: subject, text: message });
        return;
      } catch {
        // Cancelled or unsupported: fall back to WhatsApp below.
      }
    }
    window.open(`https://wa.me/?text=${encodeURIComponent(message)}`, '_blank', 'noopener');
  };

  return (
    <section
      aria-labelledby="send-heading"
      className="flex flex-col gap-3 rounded-2xl border-2 border-emerald-700 bg-emerald-50 p-4 print:hidden"
    >
      <h2 id="send-heading" className="text-xl font-bold">
        {t('send.heading')}
      </h2>
      {office ? (
        <>
          <p className="font-semibold">{t('send.to', { office: office.name })}</p>
          <p>{t('send.intro')}</p>
          {office.channels.map((channel) =>
            channel.kind === 'website' ? (
              <button
                key={`${channel.kind}-${channel.value}`}
                type="button"
                onClick={() => {
                  copyThenOpen(channel.value);
                }}
                className={`${BUTTON} border-2 border-slate-900 hover:bg-white`}
              >
                {t('send.website')}
              </button>
            ) : (
              <a
                key={`${channel.kind}-${channel.value}`}
                href={channelHref(channel, subject, message)}
                target={channel.kind === 'whatsapp' ? '_blank' : undefined}
                rel={channel.kind === 'whatsapp' ? 'noopener noreferrer' : undefined}
                className={`${BUTTON} bg-slate-900 text-white hover:bg-slate-700`}
              >
                {channel.kind === 'phone' &&
                  t('send.call', { number: displayNumber(channel.value) })}
                {channel.kind === 'whatsapp' && t('send.whatsapp')}
                {channel.kind === 'sms' && t('send.sms')}
                {channel.kind === 'email' && t('send.email')}
              </a>
            ),
          )}
          {office.channels.some((channel) => channel.kind === 'phone') && (
            <p className="text-sm">{t('send.callHint')}</p>
          )}
          {!office.verified && (
            <div className="rounded-lg border-2 border-amber-600 bg-amber-50 p-3 text-sm">
              <p>{t('send.unverified')}</p>
              <details className="mt-1">
                <summary className="cursor-pointer font-semibold">{t('send.sources')}</summary>
                <ul className="mt-1 list-disc ps-5">
                  {office.sources.map((source) => (
                    <li key={source} className="break-all">
                      <a
                        href={source}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="underline"
                      >
                        {new URL(source).hostname}
                      </a>
                    </li>
                  ))}
                </ul>
              </details>
            </div>
          )}
        </>
      ) : (
        <>
          <p>{t('send.unknown')}</p>
          <button
            type="button"
            onClick={() => void share()}
            className={`${BUTTON} bg-slate-900 text-white hover:bg-slate-700`}
          >
            {t('send.share')}
          </button>
        </>
      )}
      {onSent && (
        <button
          type="button"
          onClick={onSent}
          className={`${BUTTON} border-2 border-emerald-800 text-emerald-900 hover:bg-white`}
        >
          {t('send.done')}
        </button>
      )}
    </section>
  );
}
