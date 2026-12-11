import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { LocationButton } from '../../src/components/LocationButton';
import { detectAddress, formatAddress, NOMINATIM_REVERSE } from '../../src/lib/location';
import { flowAt } from './flowFixtures';
import { jsonResponse, mockApi, renderApp, renderWithProviders, signedInClient } from './helpers';

/** What Nominatim answers for a village in Wayanad (sample data). */
const WAYANAD = {
  address: {
    road: 'Temple Road',
    village: 'Panamaram',
    county: 'Mananthavady',
    state_district: 'Wayanad',
    state: 'Kerala',
    postcode: '670 721',
    country: 'India',
  },
};

function fakeGeolocation(result: { lat: number; lon: number } | { code: number }): Geolocation {
  return {
    getCurrentPosition: (ok: PositionCallback, fail?: PositionErrorCallback | null): void => {
      if ('code' in result) {
        fail?.({
          code: result.code,
          message: '',
          PERMISSION_DENIED: 1,
          POSITION_UNAVAILABLE: 2,
          TIMEOUT: 3,
        });
      } else {
        ok({ coords: { latitude: result.lat, longitude: result.lon } } as GeolocationPosition);
      }
    },
    watchPosition: vi.fn(),
    clearWatch: vi.fn(),
  };
}

const HERE = { lat: 11.7712345, lon: 76.0698765 };

function lookupUrl(lat: number, lon: number): string {
  const query = new URLSearchParams({
    format: 'jsonv2',
    addressdetails: '1',
    zoom: '18',
    'accept-language': 'en',
    lat: lat.toFixed(4),
    lon: lon.toFixed(4),
  });
  return `${NOMINATIM_REVERSE}?${query.toString()}`;
}

function setGeolocation(geolocation: Geolocation | undefined): void {
  Object.defineProperty(navigator, 'geolocation', { value: geolocation, configurable: true });
}

afterEach(() => {
  vi.unstubAllGlobals();
  setGeolocation(undefined);
});

describe('formatAddress', () => {
  it('builds the address, PIN code and place name', () => {
    expect(formatAddress(WAYANAD.address)).toEqual({
      address: 'Temple Road, Panamaram, Mananthavady, Wayanad, Kerala',
      pinCode: '670721',
      place: 'Panamaram, Wayanad, Kerala',
    });
  });

  it('drops repeated parts and odd postcodes', () => {
    const found = formatAddress({
      city: 'Pune',
      state_district: 'Pune',
      state: 'Maharashtra',
      postcode: '41100',
    });
    expect(found).toEqual({
      address: 'Pune, Maharashtra',
      pinCode: null,
      place: 'Pune, Maharashtra',
    });
  });
});

describe('detectAddress', () => {
  it('asks the phone, then OpenStreetMap, with rounded coordinates', async () => {
    const fetchFn = vi.fn(() => Promise.resolve(jsonResponse(WAYANAD)));

    const found = await detectAddress({ geolocation: fakeGeolocation(HERE), fetchFn });

    expect(found.pinCode).toBe('670721');
    expect(fetchFn).toHaveBeenCalledWith(lookupUrl(HERE.lat, HERE.lon), {
      headers: { Accept: 'application/json' },
    });
    expect(lookupUrl(HERE.lat, HERE.lon)).toContain('lat=11.7712&lon=76.0699');
  });

  it.each([
    [{ code: 1 }, 'denied'],
    [{ code: 2 }, 'unavailable'],
    [{ code: 3 }, 'unavailable'],
  ])('maps phone errors (%o) to %s', async (error, problem) => {
    await expect(detectAddress({ geolocation: fakeGeolocation(error) })).rejects.toMatchObject({
      problem,
    });
  });

  it('says so when the phone has no location at all', async () => {
    await expect(detectAddress({ geolocation: undefined })).rejects.toMatchObject({
      problem: 'unsupported',
    });
  });

  it.each([
    ['an HTTP error', () => Promise.resolve(jsonResponse({}, 503))],
    ['no address', () => Promise.resolve(jsonResponse({ error: 'Unable to geocode' }))],
    ['an empty address', () => Promise.resolve(jsonResponse({ address: { country: 'India' } }))],
    ['a network failure', () => Promise.reject(new TypeError('offline'))],
  ])('fails cleanly on %s', async (_name, answer) => {
    await expect(
      detectAddress({ geolocation: fakeGeolocation(HERE), fetchFn: vi.fn(answer) }),
    ).rejects.toMatchObject({ problem: 'lookupFailed' });
  });
});

describe('LocationButton', () => {
  it('shows where the position goes, and the place it found', async () => {
    const onFound = vi.fn();
    const deps = {
      geolocation: fakeGeolocation(HERE),
      fetchFn: vi.fn(() => Promise.resolve(jsonResponse(WAYANAD))),
    };

    renderWithProviders(<LocationButton onFound={onFound} deps={deps} />);

    expect(screen.getByText(/goes to OpenStreetMap/)).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: /Use my current location/ }));

    expect(await screen.findByText(/Found: Panamaram, Wayanad, Kerala/)).toBeVisible();
    expect(screen.getByText(/© OpenStreetMap contributors/)).toBeVisible();
    expect(onFound).toHaveBeenCalledWith(expect.objectContaining({ pinCode: '670721' }));
  });

  it('explains a refused permission', async () => {
    renderWithProviders(
      <LocationButton onFound={vi.fn()} deps={{ geolocation: fakeGeolocation({ code: 1 }) }} />,
    );

    await userEvent.click(screen.getByRole('button', { name: /Use my current location/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/permission was not given/);
  });

  it('explains any other failure', async () => {
    renderWithProviders(<LocationButton onFound={vi.fn()} deps={{ geolocation: undefined }} />);

    await userEvent.click(screen.getByRole('button', { name: /Use my current location/ }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/could not find your location/);
  });
});

describe('in the journey', () => {
  it('adds the place to the problem, and fills the details form from it', async () => {
    setGeolocation(fakeGeolocation(HERE));
    mockApi({ [`GET ${lookupUrl(HERE.lat, HERE.lon)}`]: () => jsonResponse(WAYANAD) });

    renderApp({ route: '/talk', flow: flowAt('talk'), client: await signedInClient() });
    await userEvent.type(await screen.findByLabelText('Or type your problem'), 'No water');
    await userEvent.click(screen.getByRole('button', { name: /Use my current location/ }));

    expect(await screen.findByLabelText('Or type your problem')).toHaveValue(
      'No water\nMy location: Panamaram, Wayanad, Kerala',
    );
  });

  it('fills the address and PIN code on the details form', async () => {
    setGeolocation(fakeGeolocation(HERE));
    mockApi({ [`GET ${lookupUrl(HERE.lat, HERE.lon)}`]: () => jsonResponse(WAYANAD) });
    const flow = { ...flowAt('details'), personalRef: null };

    renderApp({ route: '/details', flow, client: await signedInClient() });
    await userEvent.click(await screen.findByRole('button', { name: /Use my current location/ }));

    expect(await screen.findByLabelText(/Full postal address/)).toHaveValue(
      'Temple Road, Panamaram, Mananthavady, Wayanad, Kerala',
    );
    expect(screen.getByLabelText(/PIN code/)).toHaveValue('670721');
  });

  it('starts the details form from a place found earlier', async () => {
    mockApi({});
    const location = {
      address: 'Panamaram, Wayanad, Kerala',
      pinCode: '670721',
      place: 'Panamaram',
    };
    const flow = { ...flowAt('details'), personalRef: null, location };

    renderApp({ route: '/details', flow, client: await signedInClient() });

    expect(await screen.findByLabelText(/Full postal address/)).toHaveValue(location.address);
    expect(screen.getByLabelText(/PIN code/)).toHaveValue('670721');
  });
});
