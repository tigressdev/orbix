import { beforeEach, describe, expect, it } from 'vitest';
import { useStudio } from '@/stores/studio';
import type { Meta, PersistedState } from '@/types';

const meta = { fx: { latest_day: 'd', latest: { BRL: 5, RUB: 80 }, days: {} }, default_budget: 3000 } as unknown as Meta;
beforeEach(() => { localStorage.clear(); useStudio.setState({ ready: false, viewOnly: false }); });

describe('Explore marks', () => {
  it('saves, changes status, keeps notes and removes without touching scenarios', () => {
    useStudio.getState().hydrate('helen', meta, null);
    const scenarios = useStudio.getState().scenarios;
    useStudio.getState().setExploreMark('novotel-budapest-city', { status: 'SAVED' });
    useStudio.getState().setExploreMark('novotel-budapest-city', { status: 'SHORTLISTED', note: 'pool + sauna' });
    const m = useStudio.getState().explore['novotel-budapest-city']!;
    expect(m.status).toBe('SHORTLISTED'); expect(m.note).toBe('pool + sauna'); expect(m.t).toBeGreaterThan(0);
    expect(useStudio.getState().scenarios).toBe(scenarios);                       // the itinerary is never modified
    useStudio.getState().setExploreMark('novotel-budapest-city', null);
    expect(useStudio.getState().explore).toEqual({});
  });
  it('is read-only when viewing another traveller and restores saved marks on hydrate', () => {
    const saved = { v: 1, prefs: {}, scenarios: [], activeId: '', compare: [], history: [], hotel: {}, explore: { 'dest:shenzhen': { status: 'SAVED', t: 1 } } } as unknown as PersistedState;
    useStudio.getState().hydrate('helen', meta, { ...saved, scenarios: [{ id: 's', name: 'A', saved: false, createdAt: 0, rootId: 'r', focusId: 'r', nodes: { r: { id: 'r', parent: null, leg: null, note: '' } } }] } as unknown as PersistedState);
    expect(useStudio.getState().explore['dest:shenzhen']?.status).toBe('SAVED');
    useStudio.setState({ viewOnly: true });
    useStudio.getState().setExploreMark('dest:beijing', { status: 'SAVED' });
    expect(useStudio.getState().explore['dest:beijing']).toBeUndefined();
  });
});
