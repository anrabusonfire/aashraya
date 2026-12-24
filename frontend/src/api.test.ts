import {describe,it,expect} from 'vitest';
import {safeSource} from './api';
import {ne} from './i18n';
describe('source URLs',()=>{
  it('rejects executable, local and credential-bearing URLs',()=>{
    for(const url of ['javascript:alert(1)','data:text/html,test','file:///C:/test','https://a:b@example.com',null])expect(safeSource(url)).toBeUndefined();
  });
  it('preserves the exact reviewed notice path',()=>expect(safeSource('https://example.gov.np/notices/123?lang=ne')).toBe('https://example.gov.np/notices/123?lang=ne'));
});
describe('language resources',()=>{
  it('has translated navigation, timing states and sensitive consent',()=>{
    for(const key of ['Discover & explore','Saved schemes','My profile','application_closed','expired','I consent to using my optional sensitive selections for recommendations.'])expect(ne[key]).toMatch(/[\u0900-\u097F]/);
  });
});
