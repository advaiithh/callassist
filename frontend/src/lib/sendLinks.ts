import type { OfficeChannel } from './conversation';

/**
 * The link that opens one channel of a local office with the complaint already
 * filled in: the dialler, WhatsApp, SMS or email. The citizen presses send.
 */
export function channelHref(channel: OfficeChannel, subject: string, message: string): string {
  const text = encodeURIComponent(message);
  switch (channel.kind) {
    case 'phone':
      return `tel:${channel.value}`;
    case 'whatsapp':
      return `https://wa.me/${channel.value}?text=${text}`;
    case 'sms':
      return `sms:${channel.value}?body=${text}`;
    case 'email':
      return `mailto:${channel.value}?subject=${encodeURIComponent(subject)}&body=${text}`;
    case 'website':
      return channel.value;
  }
}

/** A phone number in readable groups (1916 stays 1916). */
export function displayNumber(value: string): string {
  return value.length > 6 ? value.replace(/(\d{3,4})(?=(\d{4})+$)/g, '$1 ') : value;
}
