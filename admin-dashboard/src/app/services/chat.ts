import { Injectable, OnDestroy } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, BehaviorSubject, Subject } from 'rxjs';
import { environment } from '../../environments/environment';
import { webSocket, WebSocketSubject } from 'rxjs/webSocket';

export interface Contact {
  phone_number: string;
  profile_name?: string;
  bot_status: 'bot_active' | 'human_handoff';
  last_active: string;
}

export interface ChatMessage {
  sender: 'user' | 'bot' | 'tool';
  text: string;
}

export interface WsEvent {
  type: string;
  phone_number?: string;
  bot_status?: 'bot_active' | 'human_handoff';
  message?: ChatMessage;
}

@Injectable({
  providedIn: 'root'
})
export class ChatService implements OnDestroy {
  private apiUrl = environment.apiUrl;
  private wsUrl = environment.wsUrl;
  
  private socket$!: WebSocketSubject<WsEvent>;
  
  // Streams reactivos
  public wsEvents$ = new Subject<WsEvent>();

  constructor(private http: HttpClient) {
    this.connectWs();
  }

  private connectWs() {
    this.socket$ = webSocket(this.wsUrl);
    this.socket$.subscribe({
      next: (msg) => this.wsEvents$.next(msg),
      error: (err) => {
        console.error("WebSocket error", err);
        // Implementar lógica de reconexión si es necesario
        setTimeout(() => this.connectWs(), 3000);
      },
      complete: () => console.warn("WebSocket cerrado")
    });
  }

  getContacts(): Observable<{contacts: Contact[]}> {
    return this.http.get<{contacts: Contact[]}>(`${this.apiUrl}/contacts`);
  }

  getChatHistory(phoneNumber: string): Observable<{messages: ChatMessage[]}> {
    return this.http.get<{messages: ChatMessage[]}>(`${this.apiUrl}/chats/${phoneNumber}`);
  }

  updateStatus(phoneNumber: string, status: 'bot_active' | 'human_handoff'): Observable<any> {
    return this.http.post(`${this.apiUrl}/chats/${phoneNumber}/status`, { status });
  }

  sendMessage(phoneNumber: string, message: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/chats/${phoneNumber}/send`, { message });
  }
  
  closeChat(phoneNumber: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/chats/${phoneNumber}/close`, {});
  }
  
  sendTypingIndicator(phoneNumber: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/chats/${phoneNumber}/typing`, {});
  }
  
  ngOnDestroy() {
    if (this.socket$) {
      this.socket$.complete();
    }
  }
}
