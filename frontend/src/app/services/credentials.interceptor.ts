import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { CsrfService } from './csrf.service';
import { Router } from '@angular/router';
import { catchError } from 'rxjs/operators';
import { throwError } from 'rxjs';

export const credentialsInterceptor: HttpInterceptorFn = (req, next) => {
  const csrfService = inject(CsrfService);
  const router = inject(Router);
  const token = csrfService.getToken();
  const jwtToken = localStorage.getItem('jwt_token');

  let cloneHeaders = req.headers;
  if (token && ['POST', 'PUT', 'DELETE', 'PATCH'].includes(req.method)) {
    cloneHeaders = cloneHeaders.set('X-CSRF-Token', token);
  }
  if (jwtToken) {
    cloneHeaders = cloneHeaders.set('Authorization', `Bearer ${jwtToken}`);
  }

  const modifiedReq = req.clone({
    withCredentials: true,
    headers: cloneHeaders
  });

  return next(modifiedReq).pipe(
    catchError(err => {
      // If 401 Unauthorized or 403 Forbidden is returned from API (meaning token expired or invalid)
      if (err.status === 401 || err.status === 403) {
        localStorage.removeItem('current_user');
        localStorage.removeItem('jwt_token');
        router.navigate(['/login']);
      }
      return throwError(() => err);
    })
  );
};

