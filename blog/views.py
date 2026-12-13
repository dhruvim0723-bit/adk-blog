from django.shortcuts import render, get_object_or_404, redirect
from django.db.models import Q
from .models import Post, Category
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import UserCreationForm
from django.core.cache import cache
from django.http import HttpResponseForbidden


def post_list(request):
    category_slug = request.GET.get('category')
    query = request.GET.get('q', '').strip()
    categories = Category.objects.all()
    posts = Post.objects.filter(status='published')

    active_category = None
    if category_slug:
        active_category = get_object_or_404(Category, slug=category_slug)
        posts = posts.filter(category=active_category)

    if query:
        posts = posts.filter(
            Q(title__icontains=query) | Q(content__icontains=query)
        )

    return render(request, 'blog/post_list.html', {
        'posts': posts,
        'categories': categories,
        'active_category': active_category,
        'query': query,
    })


def post_detail(request, slug):
    post = get_object_or_404(Post, slug=slug, status='published')
    comments = post.comments.filter(active=True)

    if request.method == 'POST':
        name = request.POST.get('name')
        email = request.POST.get('email')
        body = request.POST.get('body')
        if name and email and body:
            post.comments.create(name=name, email=email, body=body)
            return redirect('post_detail', slug=post.slug)

    return render(request, 'blog/post_detail.html', {
        'post': post,
        'comments': comments,
    })


def role_required(allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')
            user_role = getattr(getattr(request.user, 'profile', None), 'role', 'reader')
            if user_role not in allowed_roles and not request.user.is_superuser:
                return HttpResponseForbidden("You do not have permission to access this page.")
            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


def register_view(request):
    if request.user.is_authenticated:
        return redirect('post_list')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            selected_role = request.POST.get('role', 'reader')
            if selected_role in ('reader', 'author'):
                user.profile.role = selected_role
                user.profile.save()
            login(request, user)
            messages.success(request, f"Welcome to ADK Blog, {user.username}!")
            return redirect('post_list')
    else:
        form = UserCreationForm()

    return render(request, 'blog/register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('post_list')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        client_ip = request.META.get('REMOTE_ADDR', 'unknown')
        cache_key = f"login_attempts_{client_ip}_{username.lower()}"
        attempts = cache.get(cache_key, 0)

        if attempts >= 5:
            messages.error(request, "Too many failed login attempts. Please wait 5 minutes and try again.")
            return render(request, 'blog/login.html')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            cache.delete(cache_key)
            login(request, user)
            return redirect('post_list')
        else:
            attempts += 1
            cache.set(cache_key, attempts, timeout=300)
            remaining = max(0, 5 - attempts)
            messages.error(request, f"Invalid username or password. {remaining} attempt(s) left.")

    return render(request, 'blog/login.html')


def logout_view(request):
    logout(request)
    return redirect('post_list')