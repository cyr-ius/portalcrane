import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideTranslateService } from '@ngx-translate/core';

import { AccountsConfigPanel } from './accounts-config-panel';

describe('AccountsConfigPanel', () => {
  let component: AccountsConfigPanel;
  let fixture: ComponentFixture<AccountsConfigPanel>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AccountsConfigPanel],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideTranslateService()],
    }).compileComponents();

    fixture = TestBed.createComponent(AccountsConfigPanel);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
