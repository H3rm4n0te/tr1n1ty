#include "lru.h"

#include <stddef.h>

void lru_init(lru_list *l)
{
    l->head.prev = l->head.next = &l->head;
}

int lru_empty(const lru_list *l)
{
    return l->head.next == &l->head;
}

void lru_push_front(lru_list *l, lru_node *n)
{
    n->prev = &l->head;
    n->next = l->head.next;
    l->head.next->prev = n;
    l->head.next = n;
}

void lru_remove(lru_node *n)
{
    n->prev->next = n->next;
    n->next->prev = n->prev;
    n->prev = n->next = NULL;
}

void lru_move_front(lru_list *l, lru_node *n)
{
    if (l->head.next == n)
        return;
    lru_remove(n);
    lru_push_front(l, n);
}

lru_node *lru_back(lru_list *l)
{
    return lru_empty(l) ? NULL : l->head.prev;
}

lru_node *lru_prev(lru_list *l, lru_node *n)
{
    return n->prev == &l->head ? NULL : n->prev;
}
