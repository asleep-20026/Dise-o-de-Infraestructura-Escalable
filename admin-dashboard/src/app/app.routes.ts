import { Routes } from '@angular/router';
import { DashboardPageComponent } from './pages/dashboard-page/dashboard-page';
import { TermsPageComponent } from './pages/terms-page/terms-page';

export const routes: Routes = [
  { path: '', component: DashboardPageComponent },
  { path: 'terms', component: TermsPageComponent }
];
